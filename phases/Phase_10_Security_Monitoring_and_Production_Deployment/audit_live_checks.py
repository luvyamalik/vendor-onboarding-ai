"""Read-only Phase 10 live checks. Never prints secret values."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / "backend" / ".env", override=False)


def main() -> int:
    print("=== local API probes ===")
    base = "http://127.0.0.1:8000"
    with httpx.Client(timeout=15.0) as client:
        health = client.get(f"{base}/api/health")
        print("health", health.status_code, health.text)
        worker = client.get(f"{base}/api/health/worker")
        print("worker", worker.status_code, worker.text)
        evil = client.get(f"{base}/api/health", headers={"Origin": "https://evil.example"})
        print("cors_evil", evil.status_code, "acao=", evil.headers.get("access-control-allow-origin"))
        good = client.get(f"{base}/api/health", headers={"Origin": "http://localhost:5173"})
        print("cors_good", good.status_code, "acao=", good.headers.get("access-control-allow-origin"))
        preflight = client.options(
            f"{base}/api/auth/login",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        print(
            "preflight_evil",
            preflight.status_code,
            "acao=",
            preflight.headers.get("access-control-allow-origin"),
        )
        docs = client.get(f"{base}/openapi.json")
        text = docs.text.lower()
        print("openapi_has_service_role", "service_role" in text)
        print("openapi_has_jwt_secret", "jwt_secret" in text)

    print("=== storage privacy ===")
    supabase = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "vendor-docs")
    headers = {"Authorization": f"Bearer {key}", "apikey": key}
    with httpx.Client(timeout=15.0) as client:
        meta = client.get(f"{supabase}/storage/v1/bucket/{bucket}", headers=headers)
        print("bucket_status", meta.status_code)
        if meta.status_code == 200:
            payload = meta.json()
            print("bucket_public", payload.get("public"))
            print("bucket_name", payload.get("name") or payload.get("id"))
            print("file_size_limit", payload.get("file_size_limit"))
            print("allowed_mime_types", payload.get("allowed_mime_types"))
        public = client.get(f"{supabase}/storage/v1/object/public/{bucket}/does-not-exist.pdf")
        print("public_object_status", public.status_code)
        anon = client.get(f"{supabase}/storage/v1/object/{bucket}/does-not-exist.pdf")
        print("anon_object_status", anon.status_code)

    print("=== db audit trigger and host ===")
    url = os.environ["DATABASE_URL"]
    parsed = urlparse(url)
    print("db_host", parsed.hostname)
    print("db_name", (parsed.path or "").lstrip("/"))
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'audit_events%'")
            print("audit_triggers", [row[0] for row in cur.fetchall()])
            cur.execute("SELECT to_regclass('public.worker_heartbeats')")
            print("worker_heartbeats", cur.fetchone()[0])
            cur.execute("SELECT count(*) FROM processing_jobs WHERE status='queued'")
            print("queued_jobs", cur.fetchone()[0])
            cur.execute("SELECT email, role FROM users WHERE email LIKE '%@demo.local' ORDER BY email")
            print("demo_users", cur.fetchall())
            try:
                cur.execute("UPDATE audit_events SET event_type = event_type WHERE false")
                print("audit_update_where_false", "accepted")
            except Exception as exc:
                conn.rollback()
                print("audit_update_where_false", type(exc).__name__)
            try:
                cur.execute(
                    "UPDATE audit_events SET event_type = event_type WHERE id = (SELECT id FROM audit_events LIMIT 1)"
                )
                conn.rollback()
                print("audit_update_row", "UNBLOCKED")
            except Exception as exc:
                conn.rollback()
                print("audit_update_row", type(exc).__name__, str(exc).splitlines()[0][:120])
            try:
                cur.execute(
                    "DELETE FROM audit_events WHERE id = (SELECT id FROM audit_events LIMIT 1)"
                )
                conn.rollback()
                print("audit_delete_row", "UNBLOCKED")
            except Exception as exc:
                conn.rollback()
                print("audit_delete_row", type(exc).__name__, str(exc).splitlines()[0][:120])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
