"""Lightweight HTTPS client for Supabase PostgREST & Storage (zero extra SDK bloat).

Used automatically when SUPABASE_URL and (SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY)
are configured in environment variables (e.g. on Vercel serverless deployments).
When unset, local modules fall back cleanly to local SQLite and filesystem storage.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import requests

DEFAULT_OUTPUTS_BUCKET = "sv-outputs"


def get_supabase_creds() -> tuple[str, str]:
    url = (os.environ.get("SUPABASE_URL") or "").strip().rstrip("/")
    key = (
        os.environ.get("SUPABASE_SECRET_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or ""
    ).strip()
    return url, key


def is_supabase_enabled() -> bool:
    url, key = get_supabase_creds()
    return bool(url and key)


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    _, key = get_supabase_creds()
    h = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if extra:
        h.update(extra)
    return h


def _rest_url(table: str) -> str:
    url, _ = get_supabase_creds()
    return f"{url}/rest/v1/{table}"


def _check(resp: requests.Response, ctx: str) -> None:
    if resp.status_code >= 400:
        raise RuntimeError(f"Supabase {ctx} error ({resp.status_code}): {resp.text[:280]}")


def sb_select(
    table: str,
    filters: dict[str, str] | None = None,
    *,
    columns: str = "*",
    order: str = "",
    limit: int | None = None,
) -> list[dict[str, Any]]:
    params: dict[str, str] = {"select": columns}
    if filters:
        params.update(filters)
    if order:
        params["order"] = order
    if limit is not None:
        params["limit"] = str(int(limit))
    resp = requests.get(_rest_url(table), headers=_headers(), params=params, timeout=15)
    _check(resp, f"SELECT {table}")
    data = resp.json()
    return data if isinstance(data, list) else []


def sb_select_one(
    table: str,
    filters: dict[str, str],
    *,
    columns: str = "*",
) -> dict[str, Any] | None:
    rows = sb_select(table, filters, columns=columns, limit=1)
    return rows[0] if rows else None


def sb_insert(
    table: str,
    row: dict[str, Any],
    *,
    upsert: bool = False,
    on_conflict: str = "",
) -> dict[str, Any]:
    prefer = "return=representation"
    params: dict[str, str] = {}
    if upsert:
        prefer = "resolution=merge-duplicates,return=representation"
        if on_conflict:
            params["on_conflict"] = on_conflict
    resp = requests.post(
        _rest_url(table),
        headers=_headers({"Prefer": prefer}),
        params=params,
        json=row,
        timeout=15,
    )
    _check(resp, f"INSERT {table}")
    data = resp.json()
    if isinstance(data, list) and data:
        return data[0]
    return data if isinstance(data, dict) else {}


def sb_update(table: str, filters: dict[str, str], values: dict[str, Any]) -> list[dict[str, Any]]:
    resp = requests.patch(
        _rest_url(table),
        headers=_headers({"Prefer": "return=representation"}),
        params=filters,
        json=values,
        timeout=15,
    )
    _check(resp, f"UPDATE {table}")
    data = resp.json()
    return data if isinstance(data, list) else []


def sb_delete(table: str, filters: dict[str, str]) -> None:
    resp = requests.delete(
        _rest_url(table),
        headers=_headers(),
        params=filters,
        timeout=15,
    )
    _check(resp, f"DELETE {table}")


# ---------- Storage helpers ----------

def sb_storage_upload(
    bucket: str,
    obj_path: str,
    content: bytes,
    content_type: str = "application/octet-stream",
    upsert: bool = True,
) -> str:
    url, key = get_supabase_creds()
    clean = obj_path.lstrip("/")
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": content_type,
        "x-upsert": "true" if upsert else "false",
    }
    resp = requests.post(
        f"{url}/storage/v1/object/{quote(bucket)}/{quote(clean, safe='/')}",
        headers=headers,
        data=content,
        timeout=30,
    )
    _check(resp, f"STORAGE UPLOAD {bucket}/{clean}")
    return clean


def sb_storage_download(bucket: str, obj_path: str) -> bytes | None:
    url, key = get_supabase_creds()
    clean = obj_path.lstrip("/")
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    resp = requests.get(
        f"{url}/storage/v1/object/authenticated/{quote(bucket)}/{quote(clean, safe='/')}",
        headers=headers,
        timeout=25,
    )
    if resp.status_code == 404:
        return None
    _check(resp, f"STORAGE GET {bucket}/{clean}")
    return resp.content


def sb_storage_delete(bucket: str, paths: list[str]) -> None:
    if not paths:
        return
    url, _ = get_supabase_creds()
    resp = requests.delete(
        f"{url}/storage/v1/object/{quote(bucket)}",
        headers=_headers(),
        json={"prefixes": [p.lstrip("/") for p in paths]},
        timeout=15,
    )
    if resp.status_code not in (200, 204, 404):
        _check(resp, f"STORAGE DELETE {bucket}")
