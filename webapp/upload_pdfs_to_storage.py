"""One-time uploader: push local exam PDFs to Supabase Storage bucket `pyq-pdfs` (or skip >50MB).

Usage (PowerShell):
  $env:SUPABASE_URL = "https://wutfkvhkvggdnortshia.supabase.co"
  $env:SUPABASE_SECRET_KEY = "YOUR_SERVICE_ROLE_OR_SECRET_KEY"
  python webapp/upload_pdfs_to_storage.py

After upload completes, set on Vercel:
  PDF_BASE_URL = https://wutfkvhkvggdnortshia.supabase.co/storage/v1/object/public/pyq-pdfs
(Note: Cloudflare R2 is recommended if total PDFs exceed Supabase Free tier's 1 GB quota.)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supabase_store import get_supabase_creds, is_supabase_enabled

ROOT = Path(__file__).resolve().parent.parent
EXAM_DIRS = ["Jee", "Neet", "Ap eamcet", "ts eamcet"]
BUCKET = os.environ.get("PDF_BUCKET", "pyq-pdfs")
MAX_BYTES = 50 * 1024 * 1024  # Supabase Free global max file size


def ensure_public_bucket(url: str, key: str) -> None:
    r = requests.post(
        f"{url}/storage/v1/bucket",
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"id": BUCKET, "name": BUCKET, "public": True},
        timeout=15,
    )
    if r.status_code not in (200, 201, 409):
        print(f"Bucket note ({r.status_code}): {r.text[:200]}")


def main() -> None:
    if not is_supabase_enabled():
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SECRET_KEY first.")
    url, key = get_supabase_creds()
    ensure_public_bucket(url, key)
    uploaded = skipped = failed = 0
    for dname in EXAM_DIRS:
        folder = ROOT / dname
        if not folder.exists():
            continue
        for pdf in sorted(folder.rglob("*.pdf")):
            rel = str(pdf.relative_to(ROOT)).replace("\\", "/")
            sz = pdf.stat().st_size
            if sz > MAX_BYTES:
                print(f"SKIP (>50MB): {rel} ({sz/1024/1024:.1f} MB)")
                skipped += 1
                continue
            resp = requests.post(
                f"{url}/storage/v1/object/{quote(BUCKET)}/{quote(rel, safe='/')}",
                headers={
                    "apikey": key,
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/pdf",
                    "x-upsert": "true",
                },
                data=pdf.read_bytes(),
                timeout=60,
            )
            if resp.status_code < 400:
                uploaded += 1
                if uploaded % 20 == 0:
                    print(f"Uploaded {uploaded} PDFs...")
            else:
                failed += 1
                print(f"FAIL {resp.status_code}: {rel} -> {resp.text[:160]}")
    print(f"Done: uploaded={uploaded}, skipped={skipped}, failed={failed}")
    print(f"Set PDF_BASE_URL={url}/storage/v1/object/public/{BUCKET}")


if __name__ == "__main__":
    main()
