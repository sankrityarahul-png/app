"""Authentication, session management, monthly quotas, and Razorpay billing for StudyVideo Studio.

Security design:
- Passwords hashed with PBKDF2-HMAC-SHA256 (200,000 iterations, unique 16-byte salt per user).
- Session tokens are 32-byte cryptographically random strings; only SHA-256 hashes are stored in SQLite.
- Delivered via HttpOnly, SameSite=Lax cookie (`sv_session`). Set env COOKIE_SECURE=1 on HTTPS.
- Razorpay orders are created server-side from authoritative PLANS prices (never trusting client amounts).
- Payments are activated ONLY after verifying HMAC-SHA256(order_id|payment_id, RAZORPAY_KEY_SECRET)
  or X-Razorpay-Signature webhook signature via hmac.compare_digest.
- When RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are not set, checkout clearly runs in local test/demo mode.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import requests

from supabase_store import is_supabase_enabled, sb_delete, sb_insert, sb_select, sb_select_one, sb_update

_IS_VERCEL = os.environ.get("VERCEL") == "1"
DATA_DIR = Path(__file__).resolve().parent / "data"
if not _IS_VERCEL:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path("/tmp/app_users.db") if _IS_VERCEL else (DATA_DIR / "app_users.db")

SESSION_COOKIE = "sv_session"
SESSION_TTL_SEC = 30 * 24 * 3600  # 30 days
PBKDF2_ITERS = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_LOCK = threading.RLock()

# Authoritative server-side pricing & monthly quotas (OpenAI-only backed margins; all videos voiced!).
PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "id": "free",
        "name": "Free",
        "tagline": "Try visual learning & sample PYQs",
        "monthly_inr": 0,
        "yearly_inr": 0,
        "videos_per_month": 10,
        "questions_per_month": 10,
        "mock_tests_per_month": 3,
        "mock_test_questions": 30,
        "popular": False,
        "features": [
            "10 voiced step-by-step explainers / month",
            "10 exam-style practice questions / month",
            "3 mock tests / month (30 Qs each)",
            "Sample previous year papers",
            "Instant live synced reader",
        ],
    },
    "starter": {
        "id": "starter",
        "name": "Starter",
        "tagline": "For daily revision & PYQ practice",
        "monthly_inr": 149,
        "yearly_inr": 999,
        "annual_full_inr": 1788,
        "annual_savings_inr": 789,
        "annual_discount_pct": 44,
        "effective_monthly_inr": 83,
        "deal_label": "Save ₹789 • 44% OFF",
        "videos_per_month": 150,
        "questions_per_month": 150,
        "mock_tests_per_month": 15,
        "mock_test_questions": 30,
        "popular": False,
        "features": [
            "150 voiced step-by-step explainers / month",
            "150 exam-style practice questions / month",
            "15 mock tests / month (30 Qs each)",
            "All JEE, AP/TS EAMCET & NEET papers",
            "Custom duration (15–120s) + Blueprint Guides",
        ],
    },
    "pro": {
        "id": "pro",
        "name": "Pro",
        "tagline": "Best value for serious JEE, EAMCET & NEET prep",
        "monthly_inr": 299,
        "yearly_inr": 1999,
        "annual_full_inr": 3588,
        "annual_savings_inr": 1589,
        "annual_discount_pct": 44,
        "effective_monthly_inr": 167,
        "deal_label": "Save ₹1,589 • Best Value",
        "videos_per_month": 500,
        "questions_per_month": 500,
        "mock_tests_per_month": 40,
        "mock_test_questions": 30,
        "popular": True,
        "features": [
            "500 voiced step-by-step explainers / month",
            "500 exam-style practice questions / month",
            "40 mock tests / month (30 Qs each)",
            "Photo question → full step-by-step solution",
            "Full PYQ archive + saved library",
            "Download explanations to device",
        ],
    },
    "max": {
        "id": "max",
        "name": "Max",
        "tagline": "Ranker tier for intensive daily preparation",
        "monthly_inr": 499,
        "yearly_inr": 2999,
        "annual_full_inr": 5988,
        "annual_savings_inr": 2989,
        "annual_discount_pct": 50,
        "effective_monthly_inr": 250,
        "deal_label": "Save ₹2,989 • 50% OFF",
        "videos_per_month": 1200,
        "questions_per_month": 1200,
        "mock_tests_per_month": 100,
        "mock_test_questions": 30,
        "popular": False,
        "features": [
            "1,200 voiced step-by-step explainers / month",
            "1,200 exam-style practice questions / month",
            "100 mock tests / month (30 Qs each)",
            "Everything in Pro unlocked",
            "Priority generation speed",
            "Full chapter-wise & exam analytics",
        ],
    },
}

# Internal non-public tier for founder/tester accounts (not listed in /api/plans checkout).
SPECIAL_PLANS: dict[str, dict[str, Any]] = {
    "unlimited": {
        "id": "unlimited",
        "name": "Unlimited",
        "tagline": "Unrestricted testing access",
        "monthly_inr": 0,
        "yearly_inr": 0,
        "videos_per_month": 999999,
        "questions_per_month": 999999,
        "mock_tests_per_month": 999999,
        "mock_test_questions": 30,
    },
}
ALL_PLANS: dict[str, dict[str, Any]] = {**PLANS, **SPECIAL_PLANS}

# TEMPORARY LIVE RAZORPAY TEST — flip to False right after testing to restore real prices.
TEST_ONE_RUPEE_PRICING = False
if TEST_ONE_RUPEE_PRICING:
    for _pid in ("starter", "pro", "max"):
        PLANS[_pid]["monthly_inr"] = 1
        PLANS[_pid]["yearly_inr"] = 1
        PLANS[_pid]["annual_full_inr"] = 12
        PLANS[_pid]["annual_savings_inr"] = 11
        PLANS[_pid]["annual_discount_pct"] = 92
        PLANS[_pid]["effective_monthly_inr"] = 1
        PLANS[_pid]["deal_label"] = "Live Test • ₹1"


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init_auth_db() -> None:
    if is_supabase_enabled():
        return
    with _LOCK:
        c = _conn()
        try:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    phone TEXT DEFAULT '',
                    exam_target TEXT DEFAULT 'JEE',
                    password_hash TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT 'free',
                    billing_cycle TEXT DEFAULT 'none',
                    plan_expires_at REAL DEFAULT NULL,
                    videos_used_month INTEGER NOT NULL DEFAULT 0,
                    questions_used_month INTEGER NOT NULL DEFAULT 0,
                    mock_tests_used_month INTEGER NOT NULL DEFAULT 0,
                    usage_period TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    plan TEXT NOT NULL,
                    billing_cycle TEXT NOT NULL,
                    amount_paise INTEGER NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'INR',
                    razorpay_order_id TEXT NOT NULL UNIQUE,
                    razorpay_payment_id TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'created',
                    mode TEXT NOT NULL DEFAULT 'razorpay',
                    created_at REAL NOT NULL,
                    verified_at REAL DEFAULT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id);
                """
            )
            try:
                c.execute("ALTER TABLE users ADD COLUMN mock_tests_used_month INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass
            for col_sql in (
                "ALTER TABLE users ADD COLUMN google_sub TEXT DEFAULT NULL",
                "ALTER TABLE users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'password'",
                "ALTER TABLE users ADD COLUMN avatar_url TEXT NOT NULL DEFAULT ''",
            ):
                try:
                    c.execute(col_sql)
                except sqlite3.OperationalError:
                    pass
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL AND google_sub != ''")
            if not _IS_VERCEL:
                c.execute("PRAGMA journal_mode=WAL")
            c.commit()
        finally:
            c.close()


def _current_period() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERS)
    return f"pbkdf2_sha256${PBKDF2_ITERS}${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(calc.hex(), dk_hex)
    except Exception:
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalize_user_dict(row: dict[str, Any], persist_cb: Any = None) -> dict[str, Any]:
    uid = row["id"]
    period = _current_period()
    plan = row["plan"] if row["plan"] in ALL_PLANS else "free"
    exp = row.get("plan_expires_at")
    videos_used = int(row.get("videos_used_month") or 0)
    questions_used = int(row.get("questions_used_month") or 0)
    mock_tests_used = int(row.get("mock_tests_used_month") or 0)
    cycle = row.get("billing_cycle") or "none"
    dirty = False

    if row.get("usage_period") != period:
        videos_used = 0
        questions_used = 0
        mock_tests_used = 0
        dirty = True
    if plan not in {"free", "unlimited"} and exp is not None and time.time() > float(exp):
        plan = "free"
        cycle = "none"
        exp = None
        dirty = True
    if dirty and persist_cb:
        persist_cb(uid, plan, cycle, exp, videos_used, questions_used, mock_tests_used, period)

    p_info = ALL_PLANS[plan]
    return {
        "id": uid,
        "name": row["name"],
        "email": row["email"],
        "phone": row.get("phone") or "",
        "exam_target": row.get("exam_target") or "JEE",
        "plan": plan,
        "plan_name": p_info["name"],
        "is_unlimited": plan == "unlimited",
        "billing_cycle": cycle,
        "plan_expires_at": exp,
        "videos_used_month": videos_used,
        "videos_limit": p_info["videos_per_month"],
        "questions_used_month": questions_used,
        "questions_limit": p_info["questions_per_month"],
        "mock_tests_used_month": mock_tests_used,
        "mock_tests_limit": p_info["mock_tests_per_month"],
        "mock_test_questions": p_info["mock_test_questions"],
        "auth_provider": row.get("auth_provider") or "password",
        "avatar_url": row.get("avatar_url") or "",
        "usage_period": period,
        "created_at": row["created_at"],
    }


def _sb_persist_norm(uid, plan, cycle, exp, vu, qu, mu, period) -> None:
    sb_update(
        "sv_users",
        {"id": f"eq.{int(uid)}"},
        {
            "plan": plan,
            "billing_cycle": cycle,
            "plan_expires_at": exp,
            "videos_used_month": vu,
            "questions_used_month": qu,
            "mock_tests_used_month": mu,
            "usage_period": period,
        },
    )


def _normalize_user_row(c: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Reset monthly usage when month rolls over and downgrade expired paid plans safely."""
    def _persist(uid, plan, cycle, exp, vu, qu, mu, period):
        c.execute(
            "UPDATE users SET plan=?, billing_cycle=?, plan_expires_at=?, videos_used_month=?, questions_used_month=?, mock_tests_used_month=?, usage_period=? WHERE id=?",
            (plan, cycle, exp, vu, qu, mu, period, uid),
        )
        c.commit()
    return _normalize_user_dict(dict(row), _persist)


def register_user(name: str, email: str, password: str, phone: str = "", exam_target: str = "JEE") -> tuple[dict[str, Any], str]:
    clean_name = (name or "").strip()
    clean_email = (email or "").strip().lower()
    clean_phone = re.sub(r"[^\d+]", "", (phone or "").strip())[:16]
    if len(clean_name) < 2:
        raise ValueError("Please enter your full name.")
    if not EMAIL_RE.match(clean_email):
        raise ValueError("Please enter a valid email address.")
    if len(password or "") < 6:
        raise ValueError("Password must be at least 6 characters.")
    if exam_target not in {"JEE", "AP EAMCET", "TS EAMCET", "NEET", "Below 12th"}:
        exam_target = "JEE"

    pw_hash = _hash_password(password)
    now = time.time()
    period = _current_period()
    if is_supabase_enabled():
        if sb_select_one("sv_users", {"email": f"eq.{clean_email}"}, columns="id"):
            raise ValueError("An account with this email already exists — please sign in.")
        row = sb_insert(
            "sv_users",
            {
                "name": clean_name,
                "email": clean_email,
                "phone": clean_phone,
                "exam_target": exam_target,
                "password_hash": pw_hash,
                "plan": "free",
                "billing_cycle": "none",
                "usage_period": period,
                "created_at": now,
                "auth_provider": "password",
            },
        )
        token = secrets.token_urlsafe(32)
        sb_insert(
            "sv_sessions",
            {"token_hash": _hash_token(token), "user_id": row["id"], "expires_at": now + SESSION_TTL_SEC, "created_at": now},
        )
        return _normalize_user_dict(row, _sb_persist_norm), token
    with _LOCK:
        c = _conn()
        try:
            exists = c.execute("SELECT id FROM users WHERE email=?", (clean_email,)).fetchone()
            if exists:
                raise ValueError("An account with this email already exists — please sign in.")
            cur = c.execute(
                """INSERT INTO users (name, email, phone, exam_target, password_hash, plan, billing_cycle, usage_period, created_at)
                   VALUES (?, ?, ?, ?, ?, 'free', 'none', ?, ?)""",
                (clean_name, clean_email, clean_phone, exam_target, pw_hash, period, now),
            )
            uid = cur.lastrowid
            token = secrets.token_urlsafe(32)
            c.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (_hash_token(token), uid, now + SESSION_TTL_SEC, now),
            )
            c.commit()
            row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            return _normalize_user_row(c, row), token
        finally:
            c.close()


def login_user(email: str, password: str) -> tuple[dict[str, Any], str]:
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        raise ValueError("Enter both email and password.")
    now = time.time()
    if is_supabase_enabled():
        row = sb_select_one("sv_users", {"email": f"eq.{clean_email}"})
        if not row or not _verify_password(password, row["password_hash"]):
            raise ValueError("Invalid email or password.")
        token = secrets.token_urlsafe(32)
        sb_insert(
            "sv_sessions",
            {"token_hash": _hash_token(token), "user_id": row["id"], "expires_at": now + SESSION_TTL_SEC, "created_at": now},
        )
        return _normalize_user_dict(row, _sb_persist_norm), token
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT * FROM users WHERE email=?", (clean_email,)).fetchone()
            if not row or not _verify_password(password, row["password_hash"]):
                raise ValueError("Invalid email or password.")
            token = secrets.token_urlsafe(32)
            c.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (_hash_token(token), row["id"], now + SESSION_TTL_SEC, now),
            )
            # Clean old expired sessions opportunistically
            c.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            c.commit()
            return _normalize_user_row(c, row), token
        finally:
            c.close()


def get_google_client_id(runtime_keys: dict[str, str] | None = None) -> str:
    rk = runtime_keys or {}
    return (rk.get("google_client_id") or os.environ.get("GOOGLE_CLIENT_ID") or "").strip()


def login_or_register_google(
    credential: str,
    exam_target: str = "JEE",
    runtime_keys: dict[str, str] | None = None,
) -> tuple[dict[str, Any], str, bool]:
    """Verify a Google Identity Services ID token cryptographically and sign in / create the user."""
    client_id = get_google_client_id(runtime_keys)
    if not client_id:
        raise RuntimeError("Google Sign-In is not configured yet. Set GOOGLE_CLIENT_ID on the server first.")
    if not credential or len(credential) < 20:
        raise ValueError("Missing Google credential token.")

    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        idinfo = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            client_id,
            clock_skew_in_seconds=60,
        )
    except ValueError as ex:
        msg = str(ex)
        if "used too early" in msg.lower() or "expired" in msg.lower():
            # Local machine clock may be skewed vs UTC (common on Windows without NTP sync).
            # Fall back to Google's authoritative HTTPS tokeninfo verifier which enforces exact Google UTC iat/exp + signature.
            try:
                ti = requests.post(
                    "https://oauth2.googleapis.com/tokeninfo",
                    data={"id_token": credential},
                    timeout=12,
                )
            except requests.RequestException as rex:
                raise ValueError(f"Google token verification failed (clock skew + network error): {rex}")
            if ti.status_code != 200:
                raise ValueError(f"Google token verification failed: {msg}")
            idinfo = ti.json() or {}
            if idinfo.get("aud") != client_id:
                raise ValueError("Google token audience mismatch.")
        else:
            raise ValueError(f"Google token verification failed: {msg}")
    except Exception as ex:
        raise ValueError(f"Google token verification failed: {ex}")

    if idinfo.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ValueError("Invalid Google token issuer.")
    ev_flag = idinfo.get("email_verified")
    if ev_flag is not True and str(ev_flag).lower() != "true":
        raise ValueError("Your Google email address must be verified to sign in.")

    google_sub = str(idinfo.get("sub") or "").strip()
    clean_email = str(idinfo.get("email") or "").strip().lower()
    clean_name = str(idinfo.get("name") or clean_email.split("@")[0] or "Student").strip()[:80]
    avatar_url = str(idinfo.get("picture") or "").strip()
    if avatar_url and not avatar_url.startswith("https://"):
        avatar_url = ""
    if not google_sub or not EMAIL_RE.match(clean_email):
        raise ValueError("Invalid Google account profile.")
    if exam_target not in {"JEE", "AP EAMCET", "TS EAMCET", "NEET", "Below 12th"}:
        exam_target = "JEE"

    now = time.time()
    period = _current_period()
    if is_supabase_enabled():
        row = sb_select_one("sv_users", {"google_sub": f"eq.{google_sub}"})
        is_new = False
        if not row:
            row = sb_select_one("sv_users", {"email": f"eq.{clean_email}"})
            if row:
                upd = {"google_sub": google_sub}
                if avatar_url:
                    upd["avatar_url"] = avatar_url
                updated_rows = sb_update("sv_users", {"id": f"eq.{row['id']}"}, upd)
                row = updated_rows[0] if updated_rows else row
            else:
                pw_hash = _hash_password(secrets.token_urlsafe(36))
                row = sb_insert(
                    "sv_users",
                    {
                        "name": clean_name,
                        "email": clean_email,
                        "phone": "",
                        "exam_target": exam_target,
                        "password_hash": pw_hash,
                        "plan": "free",
                        "billing_cycle": "none",
                        "usage_period": period,
                        "created_at": now,
                        "google_sub": google_sub,
                        "auth_provider": "google",
                        "avatar_url": avatar_url,
                    },
                )
                is_new = True
        elif avatar_url and (row.get("avatar_url") or "") != avatar_url:
            updated_rows = sb_update("sv_users", {"id": f"eq.{row['id']}"}, {"avatar_url": avatar_url})
            row = updated_rows[0] if updated_rows else row
        token = secrets.token_urlsafe(32)
        sb_insert(
            "sv_sessions",
            {"token_hash": _hash_token(token), "user_id": row["id"], "expires_at": now + SESSION_TTL_SEC, "created_at": now},
        )
        return _normalize_user_dict(row, _sb_persist_norm), token, is_new
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT * FROM users WHERE google_sub=?", (google_sub,)).fetchone()
            is_new = False
            if not row:
                row = c.execute("SELECT * FROM users WHERE email=?", (clean_email,)).fetchone()
                if row:
                    # Google verified ownership of this email; safely attach google_sub.
                    c.execute(
                        "UPDATE users SET google_sub=?, avatar_url=CASE WHEN ? != '' THEN ? ELSE avatar_url END WHERE id=?",
                        (google_sub, avatar_url, avatar_url, row["id"]),
                    )
                    c.commit()
                    row = c.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
                else:
                    # Random unguessable password hash so password login cannot be used for Google-only accounts.
                    pw_hash = _hash_password(secrets.token_urlsafe(36))
                    cur = c.execute(
                        """INSERT INTO users (name, email, phone, exam_target, password_hash, plan, billing_cycle, usage_period, created_at, google_sub, auth_provider, avatar_url)
                           VALUES (?, ?, '', ?, ?, 'free', 'none', ?, ?, ?, 'google', ?)""",
                        (clean_name, clean_email, exam_target, pw_hash, period, now, google_sub, avatar_url),
                    )
                    row = c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
                    is_new = True
            elif avatar_url and (row["avatar_url"] or "") != avatar_url:
                c.execute("UPDATE users SET avatar_url=? WHERE id=?", (avatar_url, row["id"]))
                c.commit()
                row = c.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()

            token = secrets.token_urlsafe(32)
            c.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
                (_hash_token(token), row["id"], now + SESSION_TTL_SEC, now),
            )
            c.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            c.commit()
            return _normalize_user_row(c, row), token, is_new
        finally:
            c.close()


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    now = time.time()
    if is_supabase_enabled():
        sess = sb_select_one("sv_sessions", {"token_hash": f"eq.{_hash_token(token)}"}, columns="user_id,expires_at")
        if not sess or float(sess["expires_at"]) < now:
            return None
        row = sb_select_one("sv_users", {"id": f"eq.{sess['user_id']}"})
        if not row:
            return None
        return _normalize_user_dict(row, _sb_persist_norm)
    with _LOCK:
        c = _conn()
        try:
            sess = c.execute(
                "SELECT user_id, expires_at FROM sessions WHERE token_hash=?",
                (_hash_token(token),),
            ).fetchone()
            if not sess or float(sess["expires_at"]) < now:
                return None
            row = c.execute("SELECT * FROM users WHERE id=?", (sess["user_id"],)).fetchone()
            if not row:
                return None
            return _normalize_user_row(c, row)
        finally:
            c.close()


def logout_token(token: str | None) -> None:
    if not token:
        return
    if is_supabase_enabled():
        sb_delete("sv_sessions", {"token_hash": f"eq.{_hash_token(token)}"})
        return
    with _LOCK:
        c = _conn()
        try:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))
            c.commit()
        finally:
            c.close()


def check_and_consume_quota(user_id: int, kind: str, amount: int = 1) -> dict[str, Any]:
    """Check monthly plan quota before generating; increments on success."""
    if kind not in {"video", "question", "mock_test"}:
        raise ValueError("Invalid quota kind.")
    if is_supabase_enabled():
        row = sb_select_one("sv_users", {"id": f"eq.{int(user_id)}"})
        if not row:
            raise PermissionError("User account not found.")
        u = _normalize_user_dict(row, _sb_persist_norm)
        is_unlim = bool(u.get("is_unlimited"))
        if kind == "video":
            if not is_unlim and u["videos_used_month"] + amount > u["videos_limit"]:
                raise LookupError(f"Monthly limit reached ({u['videos_used_month']}/{u['videos_limit']} explainers on {u['plan_name']}). Upgrade your plan to continue!")
            upd = {"videos_used_month": u["videos_used_month"] + amount}
        elif kind == "mock_test":
            if not is_unlim and u["mock_tests_used_month"] + amount > u["mock_tests_limit"]:
                raise LookupError(f"Monthly mock test limit reached ({u['mock_tests_used_month']}/{u['mock_tests_limit']} tests on {u['plan_name']}). Upgrade your plan for more 30-question mocks!")
            upd = {"mock_tests_used_month": u["mock_tests_used_month"] + amount}
        else:
            if not is_unlim and u["questions_used_month"] + amount > u["questions_limit"]:
                raise LookupError(f"Monthly limit reached ({u['questions_used_month']}/{u['questions_limit']} questions on {u['plan_name']}). Upgrade your plan to continue!")
            upd = {"questions_used_month": u["questions_used_month"] + amount}
        updated = sb_update("sv_users", {"id": f"eq.{int(user_id)}"}, upd)
        return _normalize_user_dict(updated[0] if updated else row, _sb_persist_norm)
    with _LOCK:
        c = _conn()
        try:
            row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not row:
                raise PermissionError("User account not found.")
            u = _normalize_user_row(c, row)
            is_unlim = bool(u.get("is_unlimited"))
            if kind == "video":
                if not is_unlim and u["videos_used_month"] + amount > u["videos_limit"]:
                    raise LookupError(f"Monthly limit reached ({u['videos_used_month']}/{u['videos_limit']} videos on {u['plan_name']}). Upgrade your plan to continue!")
                c.execute("UPDATE users SET videos_used_month = videos_used_month + ? WHERE id=?", (amount, user_id))
            elif kind == "mock_test":
                if not is_unlim and u["mock_tests_used_month"] + amount > u["mock_tests_limit"]:
                    raise LookupError(f"Monthly mock test limit reached ({u['mock_tests_used_month']}/{u['mock_tests_limit']} tests on {u['plan_name']}). Upgrade your plan for more 30-question mocks!")
                c.execute("UPDATE users SET mock_tests_used_month = mock_tests_used_month + ? WHERE id=?", (amount, user_id))
            else:
                if not is_unlim and u["questions_used_month"] + amount > u["questions_limit"]:
                    raise LookupError(f"Monthly limit reached ({u['questions_used_month']}/{u['questions_limit']} questions on {u['plan_name']}). Upgrade your plan to continue!")
                c.execute("UPDATE users SET questions_used_month = questions_used_month + ? WHERE id=?", (amount, user_id))
            c.commit()
            updated = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            return _normalize_user_row(c, updated)
        finally:
            c.close()


def get_razorpay_creds(runtime_keys: dict[str, str] | None = None) -> tuple[str | None, str | None, str | None]:
    rk = runtime_keys or {}
    key_id = rk.get("razorpay_key_id") or os.environ.get("RAZORPAY_KEY_ID")
    key_secret = rk.get("razorpay_key_secret") or os.environ.get("RAZORPAY_KEY_SECRET")
    webhook_secret = rk.get("razorpay_webhook_secret") or os.environ.get("RAZORPAY_WEBHOOK_SECRET")
    return key_id, key_secret, webhook_secret


def list_public_plans(runtime_keys: dict[str, str] | None = None) -> dict[str, Any]:
    kid, ksec, _ = get_razorpay_creds(runtime_keys)
    configured = bool(kid and ksec)
    rzp_mode = ("live" if kid.startswith("rzp_live_") else "test") if configured and kid else "demo"
    return {
        "plans": list(PLANS.values()),
        "razorpay_configured": configured,
        "razorpay_mode": rzp_mode,
        "razorpay_key_id": kid if configured else None,
        "currency": "INR",
    }


def _plan_amount_paise(plan_id: str, billing_cycle: str) -> int:
    if plan_id not in PLANS or plan_id == "free":
        raise ValueError("Choose a valid paid plan (Starter, Pro, or Max).")
    if billing_cycle not in {"monthly", "yearly"}:
        raise ValueError("Billing cycle must be monthly or yearly.")
    rupees = PLANS[plan_id]["yearly_inr"] if billing_cycle == "yearly" else PLANS[plan_id]["monthly_inr"]
    return int(rupees) * 100


def create_payment_order(user: dict[str, Any], plan_id: str, billing_cycle: str, runtime_keys: dict[str, str] | None = None) -> dict[str, Any]:
    amount_paise = _plan_amount_paise(plan_id, billing_cycle)
    kid, ksec, _ = get_razorpay_creds(runtime_keys)
    now = time.time()
    receipt = f"sv_{user['id']}_{int(now)}_{secrets.token_hex(3)}"

    if kid and ksec:
        try:
            resp = requests.post(
                "https://api.razorpay.com/v1/orders",
                auth=(kid, ksec),
                json={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": receipt[:40],
                    "notes": {
                        "user_id": str(user["id"]),
                        "email": user["email"],
                        "plan": plan_id,
                        "billing_cycle": billing_cycle,
                    },
                },
                timeout=20,
            )
        except requests.RequestException as ex:
            raise RuntimeError(f"Could not reach Razorpay API: {ex}")
        if resp.status_code >= 400:
            err_msg = resp.text[:240]
            try:
                err_obj = (resp.json() or {}).get("error") or {}
                if err_obj.get("description"):
                    err_msg = str(err_obj["description"])
            except Exception:
                pass
            raise RuntimeError(f"Razorpay order error ({resp.status_code}): {err_msg}")
        rzp_order = resp.json()
        order_id = rzp_order["id"]
        mode = "razorpay"
    else:
        # Clearly marked local test/sandbox order when Razorpay credentials aren't configured yet.
        order_id = f"order_demo_{secrets.token_hex(8)}"
        mode = "demo"

    if is_supabase_enabled():
        sb_insert(
            "sv_payments",
            {
                "user_id": user["id"],
                "plan": plan_id,
                "billing_cycle": billing_cycle,
                "amount_paise": amount_paise,
                "currency": "INR",
                "razorpay_order_id": order_id,
                "status": "created",
                "mode": mode,
                "created_at": now,
            },
        )
    else:
        with _LOCK:
            c = _conn()
            try:
                c.execute(
                    """INSERT INTO payments (user_id, plan, billing_cycle, amount_paise, currency, razorpay_order_id, status, mode, created_at)
                       VALUES (?, ?, ?, ?, 'INR', ?, 'created', ?, ?)""",
                    (user["id"], plan_id, billing_cycle, amount_paise, order_id, mode, now),
                )
                c.commit()
            finally:
                c.close()

    digits_phone = re.sub(r"\D", "", str(user.get("phone") or ""))
    safe_contact = digits_phone if 10 <= len(digits_phone) <= 13 else ""

    return {
        "order_id": order_id,
        "amount_paise": amount_paise,
        "amount_inr": amount_paise // 100,
        "currency": "INR",
        "plan": plan_id,
        "plan_name": PLANS[plan_id]["name"],
        "billing_cycle": billing_cycle,
        "mode": mode,
        "razorpay_key_id": kid if mode == "razorpay" else None,
        "prefill": {
            "name": user["name"],
            "email": user["email"],
            "contact": safe_contact,
        },
    }


def _activate_payment_row(c: sqlite3.Connection, prow: sqlite3.Row, payment_id: str) -> dict[str, Any]:
    now = time.time()
    duration_days = 365 if prow["billing_cycle"] == "yearly" else 30
    uroot = c.execute("SELECT * FROM users WHERE id=?", (prow["user_id"],)).fetchone()
    base_ts = now
    if uroot and uroot["plan"] == prow["plan"] and uroot["plan_expires_at"] and float(uroot["plan_expires_at"]) > now:
        base_ts = float(uroot["plan_expires_at"])
    new_exp = base_ts + duration_days * 86400

    c.execute(
        "UPDATE payments SET status='paid', razorpay_payment_id=?, verified_at=? WHERE id=?",
        (payment_id, now, prow["id"]),
    )
    c.execute(
        "UPDATE users SET plan=?, billing_cycle=?, plan_expires_at=? WHERE id=?",
        (prow["plan"], prow["billing_cycle"], new_exp, prow["user_id"]),
    )
    c.commit()
    updated = c.execute("SELECT * FROM users WHERE id=?", (prow["user_id"],)).fetchone()
    return _normalize_user_row(c, updated)


def _sb_activate_payment_row(prow: dict[str, Any], payment_id: str) -> dict[str, Any]:
    now = time.time()
    duration_days = 365 if prow["billing_cycle"] == "yearly" else 30
    uroot = sb_select_one("sv_users", {"id": f"eq.{prow['user_id']}"})
    base_ts = now
    if uroot and uroot.get("plan") == prow["plan"] and uroot.get("plan_expires_at") and float(uroot["plan_expires_at"]) > now:
        base_ts = float(uroot["plan_expires_at"])
    new_exp = base_ts + duration_days * 86400
    sb_update("sv_payments", {"id": f"eq.{prow['id']}"}, {"status": "paid", "razorpay_payment_id": payment_id, "verified_at": now})
    upd = sb_update("sv_users", {"id": f"eq.{prow['user_id']}"}, {"plan": prow["plan"], "billing_cycle": prow["billing_cycle"], "plan_expires_at": new_exp})
    return _normalize_user_dict(upd[0] if upd else uroot, _sb_persist_norm)


def _check_rzp_and_signature(prow: dict[str, Any], razorpay_order_id: str, razorpay_payment_id: str, razorpay_signature: str, runtime_keys: dict[str, str] | None) -> None:
    kid, ksec, _ = get_razorpay_creds(runtime_keys)
    if not kid or not ksec:
        raise RuntimeError("Razorpay credentials are not configured on the server.")
    if not razorpay_payment_id or not razorpay_signature:
        raise ValueError("Missing Razorpay payment ID or signature.")
    msg = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected = hmac.new(ksec.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, razorpay_signature):
        raise ValueError("Payment signature verification failed — plan was not activated.")
    try:
        p_resp = requests.get(f"https://api.razorpay.com/v1/payments/{razorpay_payment_id}", auth=(kid, ksec), timeout=15)
    except requests.RequestException as ex:
        raise RuntimeError(f"Could not verify payment with Razorpay API: {ex}")
    if p_resp.status_code >= 400:
        raise RuntimeError(f"Razorpay payment lookup failed ({p_resp.status_code}).")
    p_ent = p_resp.json()
    if (
        p_ent.get("order_id") != razorpay_order_id
        or int(p_ent.get("amount") or 0) != int(prow["amount_paise"])
        or str(p_ent.get("currency") or "").upper() != "INR"
        or p_ent.get("status") not in {"authorized", "captured"}
    ):
        raise ValueError("Payment details do not match this order — plan was not activated.")


def verify_and_activate_payment(
    user_id: int,
    razorpay_order_id: str,
    razorpay_payment_id: str = "",
    razorpay_signature: str = "",
    runtime_keys: dict[str, str] | None = None,
) -> dict[str, Any]:
    if is_supabase_enabled():
        prow = sb_select_one("sv_payments", {"razorpay_order_id": f"eq.{razorpay_order_id}", "user_id": f"eq.{int(user_id)}"})
        if not prow:
            raise ValueError("Payment order not found for this account.")
        if prow["status"] == "paid":
            uroot = sb_select_one("sv_users", {"id": f"eq.{int(user_id)}"})
            return _normalize_user_dict(uroot, _sb_persist_norm)
        if prow["mode"] == "razorpay":
            _check_rzp_and_signature(prow, razorpay_order_id, razorpay_payment_id, razorpay_signature, runtime_keys)
            return _sb_activate_payment_row(prow, razorpay_payment_id)
        kid, ksec, _ = get_razorpay_creds(runtime_keys)
        if kid and ksec:
            raise ValueError("Demo orders cannot be verified while live Razorpay keys are active.")
        return _sb_activate_payment_row(prow, f"pay_demo_{secrets.token_hex(6)}")
    with _LOCK:
        c = _conn()
        try:
            prow = c.execute(
                "SELECT * FROM payments WHERE razorpay_order_id=? AND user_id=?",
                (razorpay_order_id, user_id),
            ).fetchone()
            if not prow:
                raise ValueError("Payment order not found for this account.")
            if prow["status"] == "paid":
                uroot = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
                return _normalize_user_row(c, uroot)

            if prow["mode"] == "razorpay":
                _check_rzp_and_signature(dict(prow), razorpay_order_id, razorpay_payment_id, razorpay_signature, runtime_keys)
                return _activate_payment_row(c, prow, razorpay_payment_id)
            else:
                kid, ksec, _ = get_razorpay_creds(runtime_keys)
                if kid and ksec:
                    raise ValueError("Demo orders cannot be verified while live Razorpay keys are active.")
                return _activate_payment_row(c, prow, f"pay_demo_{secrets.token_hex(6)}")
        finally:
            c.close()


def verify_webhook_and_activate(raw_body: bytes, sig_header: str, payload: dict[str, Any] | None = None, runtime_keys: dict[str, str] | None = None) -> bool:
    import json as _json

    _, _, wh_secret = get_razorpay_creds(runtime_keys)
    if not wh_secret or not sig_header:
        return False
    expected = hmac.new(wh_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig_header):
        return False
    if payload is None:
        try:
            payload = _json.loads(raw_body.decode("utf-8") or "{}")
        except Exception:
            return False
    event = payload.get("event")
    if event in {"payment.captured", "order.paid"}:
        p_ent = ((payload.get("payload") or {}).get("payment") or {}).get("entity") or {}
        o_ent = ((payload.get("payload") or {}).get("order") or {}).get("entity") or {}
        oid = p_ent.get("order_id") or o_ent.get("id")
        pid = p_ent.get("id", "")
        paid_amt = p_ent.get("amount") if p_ent.get("amount") is not None else o_ent.get("amount_paid")
        paid_cur = str(p_ent.get("currency") or o_ent.get("currency") or "").upper()
        if oid:
            if is_supabase_enabled():
                prow = sb_select_one("sv_payments", {"razorpay_order_id": f"eq.{oid}"})
                if (
                    prow
                    and prow["status"] != "paid"
                    and (paid_amt is None or int(paid_amt) == int(prow["amount_paise"]))
                    and (not paid_cur or paid_cur == "INR")
                ):
                    _sb_activate_payment_row(prow, pid)
            else:
                with _LOCK:
                    c = _conn()
                    try:
                        prow = c.execute("SELECT * FROM payments WHERE razorpay_order_id=?", (oid,)).fetchone()
                        if (
                            prow
                            and prow["status"] != "paid"
                            and (paid_amt is None or int(paid_amt) == int(prow["amount_paise"]))
                            and (not paid_cur or paid_cur == "INR")
                        ):
                            _activate_payment_row(c, prow, pid)
                    finally:
                        c.close()
    return True


def list_user_payments(user_id: int) -> list[dict[str, Any]]:
    if is_supabase_enabled():
        rows = sb_select(
            "sv_payments",
            {"user_id": f"eq.{int(user_id)}"},
            columns="plan,billing_cycle,amount_paise,currency,razorpay_order_id,razorpay_payment_id,status,mode,created_at,verified_at",
            order="id.desc",
            limit=20,
        )
        return [
            {
                "plan": r["plan"],
                "plan_name": PLANS.get(r["plan"], {}).get("name", r["plan"]),
                "billing_cycle": r["billing_cycle"],
                "amount_inr": int(r["amount_paise"]) // 100,
                "currency": r["currency"],
                "order_id": r["razorpay_order_id"],
                "payment_id": r["razorpay_payment_id"],
                "status": r["status"],
                "mode": r["mode"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    with _LOCK:
        c = _conn()
        try:
            rows = c.execute(
                "SELECT plan, billing_cycle, amount_paise, currency, razorpay_order_id, razorpay_payment_id, status, mode, created_at, verified_at FROM payments WHERE user_id=? ORDER BY id DESC LIMIT 20",
                (user_id,),
            ).fetchall()
            return [
                {
                    "plan": r["plan"],
                    "plan_name": PLANS.get(r["plan"], {}).get("name", r["plan"]),
                    "billing_cycle": r["billing_cycle"],
                    "amount_inr": int(r["amount_paise"]) // 100,
                    "currency": r["currency"],
                    "order_id": r["razorpay_order_id"],
                    "payment_id": r["razorpay_payment_id"],
                    "status": r["status"],
                    "mode": r["mode"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        finally:
            c.close()
