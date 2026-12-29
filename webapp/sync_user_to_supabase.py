"""One-time local script: copy existing local users (incl. Unlimited test account) to Supabase sv_users.

Usage (PowerShell):
  $env:SUPABASE_URL = "https://wutfkvhkvggdnortshia.supabase.co"
  $env:SUPABASE_SECRET_KEY = "YOUR_SERVICE_ROLE_OR_SECRET_KEY"
  python webapp/sync_user_to_supabase.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supabase_store import is_supabase_enabled, sb_insert, sb_select_one


def main() -> None:
    if not is_supabase_enabled():
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SECRET_KEY first.")
    db = Path(__file__).resolve().parent / "data" / "app_users.db"
    if not db.exists():
        raise SystemExit(f"Local DB not found: {db}")

    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM users").fetchall()
    con.close()

    for r in rows:
        email = r["email"]
        existing = sb_select_one("sv_users", {"email": f"eq.{email}"}, columns="id,plan")
        if existing:
            print(f"SKIP existing: {email} (plan={existing['plan']})")
            continue
        payload = {
            "name": r["name"],
            "email": email,
            "phone": r["phone"] or "",
            "exam_target": r["exam_target"] or "JEE",
            "password_hash": r["password_hash"],
            "plan": r["plan"] or "free",
            "billing_cycle": r["billing_cycle"] or "none",
            "plan_expires_at": r["plan_expires_at"],
            "videos_used_month": int(r["videos_used_month"] or 0),
            "questions_used_month": int(r["questions_used_month"] or 0),
            "mock_tests_used_month": int(r["mock_tests_used_month"] or 0) if "mock_tests_used_month" in r.keys() else 0,
            "usage_period": r["usage_period"] or "",
            "google_sub": r["google_sub"] if "google_sub" in r.keys() else None,
            "auth_provider": r["auth_provider"] if "auth_provider" in r.keys() and r["auth_provider"] else "password",
            "avatar_url": r["avatar_url"] if "avatar_url" in r.keys() and r["avatar_url"] else "",
            "created_at": float(r["created_at"]),
        }
        sb_insert("sv_users", payload)
        print(f"MIGRATED: {email} (plan={payload['plan']})")


if __name__ == "__main__":
    main()
