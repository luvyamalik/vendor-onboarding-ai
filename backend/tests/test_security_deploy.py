"""Phase 10 security, environment separation, and deploy-safety tests."""

from __future__ import annotations

import asyncio
import hashlib
import os
import secrets
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware, _TrustedHosts

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.config import (  # noqa: E402
    DEMO_ENV_PATH,
    ENV_PATH,
    ConfigurationError,
    demo_development_target_error,
    get_settings,
    load_environment,
    resolve_app_env,
    secret_fingerprint,
    secret_is_strong,
    validate_settings,
)
from app.logging_setup import redact_text  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import JWT_ALGORITHM  # noqa: E402

FRONTEND_SRC = ROOT_DIR / "frontend" / "src"
SECRET_MARKERS = (
    "SUPABASE_SERVICE_ROLE_KEY",
    "JWT_SECRET",
    "GROQ_API_KEY",
    "DATABASE_URL",
    "AUDIT_HASH_KEY",
    "service_role",
)
DEV_JWT_SECRET = "dev-jwt-secret-value-0123456789abcdef"
DEV_AUDIT_SECRET = "dev-audit-secret-value-0123456789abcdef"
DEMO_PROJECT_REF = "demoprojectref0001"
DEV_PROJECT_REF = "devprojectref000001"


def _client() -> TestClient:
    get_settings.cache_clear()
    return TestClient(create_app())


def _strong_secret() -> str:
    return secrets.token_urlsafe(48)


def _demo_settings(**overrides: object):
    settings = get_settings()
    values = {
        "app_env": "demo",
        "database_url": f"postgresql://postgres:example@db.{DEMO_PROJECT_REF}.supabase.co:5432/postgres",
        "supabase_url": f"https://{DEMO_PROJECT_REF}.supabase.co",
        "supabase_service_role_key": "demo-service-role-key",
        "jwt_secret": _strong_secret(),
        "audit_hash_key": _strong_secret(),
        "groq_api_key": "demo-groq-key",
        "cors_origins": "https://vendor-demo.vercel.app",
        "extraction_mode": "live",
        "supabase_storage_bucket": "vendor-docs",
        "development_supabase_project_ref": DEV_PROJECT_REF,
        "development_database_host": f"db.{DEV_PROJECT_REF}.supabase.co",
        "development_jwt_secret_sha256": secret_fingerprint(DEV_JWT_SECRET),
        "development_audit_hash_key_sha256": secret_fingerprint(DEV_AUDIT_SECRET),
    }
    values.update(overrides)
    return settings.model_copy(update=values)


class SecurityDeployTests(unittest.TestCase):
    def tearDown(self) -> None:
        get_settings.cache_clear()

    def test_jwt_algorithm_is_hs256(self) -> None:
        self.assertEqual(JWT_ALGORITHM, "HS256")
        self.assertGreaterEqual(len(get_settings().jwt_secret.strip()), 32)

    def test_cors_rejects_unknown_origin_and_allows_configured_origin(self) -> None:
        os.environ["CORS_ORIGINS"] = "http://localhost:5173"
        client = _client()
        allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        denied = client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertEqual(allowed.headers.get("access-control-allow-origin"), "http://localhost:5173")
        self.assertIsNone(denied.headers.get("access-control-allow-origin"))

    def test_cors_wildcard_is_rejected(self) -> None:
        settings = get_settings()
        mutated = settings.model_copy(update={"cors_origins": "*"})
        with self.assertRaises(ConfigurationError):
            validate_settings(mutated)

    def test_demo_mode_does_not_load_development_env_file(self) -> None:
        original = {
            key: os.environ.get(key)
            for key in (
                "APP_ENV",
                "DATABASE_URL",
                "JWT_SECRET",
                "AUDIT_HASH_KEY",
                "CORS_ORIGINS",
                "SUPABASE_URL",
                "SUPABASE_SERVICE_ROLE_KEY",
                "GROQ_API_KEY",
            )
        }
        try:
            os.environ["APP_ENV"] = "demo"
            os.environ.pop("DATABASE_URL", None)
            with patch("app.config.load_dotenv") as loader:
                load_environment()
            loaded_paths = [Path(call.args[0]) for call in loader.call_args_list]
            self.assertNotIn(ENV_PATH, loaded_paths)
            if DEMO_ENV_PATH.exists():
                self.assertIn(DEMO_ENV_PATH, loaded_paths)
            self.assertEqual(resolve_app_env(), "demo")
        finally:
            for key, value in original.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            load_dotenv(ENV_PATH, override=False)
            get_settings.cache_clear()

    def test_demo_refuses_development_database_host(self) -> None:
        mutated = _demo_settings(
            database_url=f"postgresql://postgres:example@db.{DEV_PROJECT_REF}.supabase.co:5432/postgres",
        )
        with self.assertRaises(ConfigurationError) as raised:
            validate_settings(mutated)
        self.assertIn("development Supabase project", str(raised.exception))

    def test_demo_database_guard_does_not_read_local_env_files(self) -> None:
        mutated = _demo_settings(
            development_supabase_project_ref="",
            development_database_host="",
        )
        with patch("app.config.ENV_PATH") as env_path, patch("app.config.DEV_ENV_PATH") as dev_path:
            env_path.exists.return_value = True
            dev_path.exists.return_value = True
            with self.assertRaises(ConfigurationError) as raised:
                validate_settings(mutated)
        self.assertIn("DEVELOPMENT_SUPABASE_PROJECT_REF", str(raised.exception))

        error = demo_development_target_error(
            database_url=f"postgresql://postgres:example@db.{DEV_PROJECT_REF}.supabase.co:5432/postgres",
            values={
                "DEVELOPMENT_SUPABASE_PROJECT_REF": DEV_PROJECT_REF,
                "DEVELOPMENT_DATABASE_HOST": f"db.{DEV_PROJECT_REF}.supabase.co",
            },
        )
        self.assertIn("development Supabase project", error)

    def test_demo_refuses_development_project_ref_in_pooler_username(self) -> None:
        mutated = _demo_settings(
            database_url=(
                f"postgresql://postgres.{DEV_PROJECT_REF}:example@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
            ),
        )
        with self.assertRaises(ConfigurationError) as raised:
            validate_settings(mutated)
        self.assertIn("development Supabase project", str(raised.exception))

    def test_demo_accepts_separate_project_with_configured_development_identity(self) -> None:
        validate_settings(_demo_settings())

    def test_demo_requires_distinct_secrets_and_https_cors(self) -> None:
        mutated = _demo_settings(
            jwt_secret="short",
            audit_hash_key="",
            cors_origins="http://localhost:5173",
        )
        with self.assertRaises(ConfigurationError):
            validate_settings(mutated)

    def test_demo_rejects_reused_or_weak_secrets(self) -> None:
        shared = _strong_secret()
        with self.assertRaises(ConfigurationError) as reused:
            validate_settings(_demo_settings(jwt_secret=shared, audit_hash_key=shared))
        self.assertIn("independently generated", str(reused.exception))

        with self.assertRaises(ConfigurationError):
            validate_settings(_demo_settings(jwt_secret="a" * 32, audit_hash_key=_strong_secret()))

        self.assertFalse(secret_is_strong("changemechangemechangemechangeme"))
        self.assertTrue(secret_is_strong(_strong_secret()))

    def test_demo_rejects_development_secret_fingerprints(self) -> None:
        with self.assertRaises(ConfigurationError) as raised:
            validate_settings(_demo_settings(jwt_secret=DEV_JWT_SECRET))
        self.assertIn("must not reuse a development secret", str(raised.exception))

        with self.assertRaises(ConfigurationError) as raised_audit:
            validate_settings(_demo_settings(audit_hash_key=DEV_AUDIT_SECRET))
        self.assertIn("must not reuse a development secret", str(raised_audit.exception))

    def test_demo_requires_development_secret_fingerprints(self) -> None:
        with self.assertRaises(ConfigurationError) as raised:
            validate_settings(_demo_settings(development_jwt_secret_sha256=""))
        self.assertIn("DEVELOPMENT_JWT_SECRET_SHA256", str(raised.exception))

        digest = hashlib.sha256(b"not-a-valid-fingerprint").hexdigest()
        self.assertEqual(len(digest), 64)
        with self.assertRaises(ConfigurationError):
            validate_settings(_demo_settings(development_audit_hash_key_sha256="abcd"))

    def test_logs_redact_pan_gstin_cin_and_account_numbers(self) -> None:
        sample = "PAN AABCT1234C GSTIN 27AABCT1234C1Z5 CIN U25190MH2018PTC123456 account 123456789012"
        redacted = redact_text(sample)
        self.assertNotIn("AABCT1234C", redacted)
        self.assertNotIn("27AABCT1234C1Z5", redacted)
        self.assertNotIn("U25190MH2018PTC123456", redacted)
        self.assertNotIn("123456789012", redacted)
        self.assertIn("[REDACTED_PAN]", redacted)
        self.assertIn("[REDACTED_GSTIN]", redacted)
        self.assertIn("[REDACTED_CIN]", redacted)
        self.assertIn("[REDACTED_ACCOUNT]", redacted)

    def test_health_requires_storage_ok(self) -> None:
        client = _client()
        with patch("app.api.health.ping_storage", return_value="not_configured"):
            response = client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "error")
        self.assertEqual(response.json()["storage"], "not_configured")

    def test_security_headers_are_present(self) -> None:
        client = _client()
        response = client.get("/api/health")
        self.assertEqual(response.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(response.headers.get("x-frame-options"), "DENY")
        self.assertEqual(response.headers.get("referrer-policy"), "no-referrer")

    def test_frontend_source_contains_no_backend_secrets(self) -> None:
        offenders: list[str] = []
        for path in FRONTEND_SRC.rglob("*"):
            if path.suffix.lower() not in {".ts", ".tsx", ".js", ".jsx", ".css", ".html"}:
                continue
            text = path.read_text(encoding="utf-8")
            for marker in SECRET_MARKERS:
                if marker in text:
                    offenders.append(f"{path.name}:{marker}")
        self.assertEqual(offenders, [])

    def test_dockerfile_installs_tesseract_and_excludes_env_files(self) -> None:
        dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
        dockerignore = (BACKEND_DIR / ".dockerignore").read_text(encoding="utf-8")
        self.assertIn("tesseract-ocr-eng", dockerfile)
        self.assertIn("tesseract --list-langs", dockerfile)
        self.assertIn("forwarded_allow_ips.default", dockerfile)
        self.assertIn(".env", dockerignore)
        self.assertNotIn("COPY .env", dockerfile)

    def test_start_scripts_do_not_trust_all_forwarded_ips(self) -> None:
        default_allowlist = (BACKEND_DIR / "forwarded_allow_ips.default").read_text(encoding="utf-8").strip()
        self.assertNotIn("*", default_allowlist)
        self.assertIn("10.0.0.0/8", default_allowlist)
        self.assertIn("173.245.48.0/20", default_allowlist)
        for name in ("start-api.sh", "start-colocated.sh"):
            script = (BACKEND_DIR / name).read_text(encoding="utf-8")
            self.assertNotIn("--forwarded-allow-ips='*'", script)
            self.assertNotIn('--forwarded-allow-ips="*"', script)
            self.assertIn("FORWARDED_ALLOW_IPS", script)
            self.assertIn("cannot include '*'", script)
            self.assertIn("forwarded_allow_ips.default", script)

    def test_trusted_proxies_preserve_render_client_ip_and_ignore_spoofed_public_peers(self) -> None:
        allowlist = (BACKEND_DIR / "forwarded_allow_ips.default").read_text(encoding="utf-8").strip()
        trusted = _TrustedHosts(allowlist)
        self.assertIn("10.1.2.3", trusted)
        self.assertIn("173.245.48.10", trusted)
        self.assertNotIn("203.0.113.10", trusted)
        self.assertNotIn("198.51.100.20", trusted)

        client_host, _port = trusted.get_trusted_client_address("203.0.113.10, 173.245.48.10")
        self.assertEqual(client_host, "203.0.113.10")

        async def _client_after_proxy(peer: str, forwarded_for: str) -> str:
            captured: dict[str, tuple[str, int] | None] = {}

            async def app(scope, receive, send):  # type: ignore[no-untyped-def]
                captured["client"] = scope.get("client")

            middleware = ProxyHeadersMiddleware(app, trusted_hosts=allowlist)
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/api/health",
                "raw_path": b"/api/health",
                "query_string": b"",
                "headers": [(b"x-forwarded-for", forwarded_for.encode("latin1"))],
                "client": (peer, 443),
                "server": ("127.0.0.1", 8000),
            }
            await middleware(scope, None, None)
            client = captured["client"]
            assert client is not None
            return client[0]

        render_client = asyncio.run(_client_after_proxy("10.1.2.3", "203.0.113.10, 173.245.48.10"))
        self.assertEqual(render_client, "203.0.113.10")
        spoofed_client = asyncio.run(_client_after_proxy("198.51.100.20", "203.0.113.10"))
        self.assertEqual(spoofed_client, "198.51.100.20")


if __name__ == "__main__":
    unittest.main()
