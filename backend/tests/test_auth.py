"""Phase 3 authentication and authorization tests."""

from __future__ import annotations

import json
import os
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import jwt
from dotenv import load_dotenv
from fastapi import Depends
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

if len(os.environ.get("JWT_SECRET", "").strip()) < 32:
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)

from app.config import get_settings  # noqa: E402
from app.db import get_connection  # noqa: E402
from app.deps import AuthUser, require_admin, require_vendor, require_vendor_owner  # noqa: E402
from app.main import create_app  # noqa: E402
from app.rate_limit import limiter  # noqa: E402
from app.security import JWT_ALGORITHM, hash_password  # noqa: E402
from app.seed.seed_demo import EXAMPLE_CONFIG_PATH, SeedPasswordError, load_seed_users  # noqa: E402

TEST_PASSWORD = "Phase3Test#2026"


def _seed_users() -> dict[str, dict]:
    try:
        return load_seed_users(require_passwords=True)
    except SeedPasswordError as exc:
        raise unittest.SkipTest(str(exc)) from exc


def _assert_no_secrets(test: unittest.TestCase, response_text: str) -> None:
    lowered = response_text.lower()
    test.assertNotIn("password_hash", lowered)
    test.assertNotIn("$2a$", response_text)
    test.assertNotIn("$2b$", response_text)
    test.assertNotIn("$2y$", response_text)


def _client() -> TestClient:
    get_settings.cache_clear()
    limiter.reset()
    app = create_app()

    @app.get("/api/test/vendor-only")
    def vendor_only(user: AuthUser = Depends(require_vendor)) -> dict[str, str | None]:
        return {"role": user.role, "vendor_id": str(user.vendor_id) if user.vendor_id else None}

    @app.get("/api/test/admin-only")
    def admin_only(user: AuthUser = Depends(require_admin)) -> dict[str, str]:
        return {"role": user.role}

    @app.get("/api/test/vendors/{vendor_id}")
    def vendor_record(
        vendor_id: UUID,
        user: AuthUser = Depends(require_vendor_owner),
    ) -> dict[str, str]:
        return {"vendor_id": str(vendor_id), "user_id": str(user.id)}

    return TestClient(app)


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise unittest.SkipTest("DATABASE_URL must be set for Phase 3 auth tests")
        try:
            cls.seed_users = _seed_users()
        except unittest.SkipTest:
            cls.seed_users = None
        cls.vendor_a_id = uuid.uuid4()
        cls.vendor_b_id = uuid.uuid4()
        cls.vendor_a_user_id = uuid.uuid4()
        cls.vendor_b_user_id = uuid.uuid4()
        cls.vendor_a_email = f"phase3.vendor.a.{cls.vendor_a_user_id.hex}@test.local"
        cls.vendor_b_email = f"phase3.vendor.b.{cls.vendor_b_user_id.hex}@test.local"
        password_hash = hash_password(TEST_PASSWORD)
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO vendors (id) VALUES (%s), (%s)",
                    (cls.vendor_a_id, cls.vendor_b_id),
                )
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES
                        (%s, %s, %s, 'vendor', %s),
                        (%s, %s, %s, 'vendor', %s)
                    """,
                    (
                        cls.vendor_a_user_id,
                        cls.vendor_a_email,
                        password_hash,
                        cls.vendor_a_id,
                        cls.vendor_b_user_id,
                        cls.vendor_b_email,
                        password_hash,
                        cls.vendor_b_id,
                    ),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM users WHERE id IN (%s, %s)",
                    (cls.vendor_a_user_id, cls.vendor_b_user_id),
                )
                cur.execute(
                    "DELETE FROM vendors WHERE id IN (%s, %s)",
                    (cls.vendor_a_id, cls.vendor_b_id),
                )
            conn.commit()

    def setUp(self) -> None:
        self.client = _client()

    def _login(self, email: str, password: str):
        return self.client.post("/api/auth/login", json={"email": email, "password": password})

    def _auth_header(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _login_token(self, email: str, password: str) -> str:
        response = self._login(email, password)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["access_token"]

    def test_successful_login_returns_jwt_and_role(self) -> None:
        response = self._login(self.vendor_a_email, TEST_PASSWORD)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["token_type"], "bearer")
        self.assertEqual(body["user"]["email"], self.vendor_a_email)
        self.assertEqual(body["user"]["role"], "vendor")
        self.assertEqual(body["user"]["vendor_id"], str(self.vendor_a_id))
        self.assertTrue(body["access_token"])
        claims = jwt.decode(
            body["access_token"],
            get_settings().jwt_secret,
            algorithms=[JWT_ALGORITHM],
        )
        self.assertEqual(claims["sub"], str(self.vendor_a_user_id))
        self.assertEqual(claims["role"], "vendor")
        self.assertEqual(claims["vendor_id"], str(self.vendor_a_id))
        self.assertIn("exp", claims)
        self.assertIn("jti", claims)
        _assert_no_secrets(self, response.text)

    def test_example_seed_config_contains_no_passwords(self) -> None:
        payload = json.loads(EXAMPLE_CONFIG_PATH.read_text(encoding="utf-8"))
        for user in payload["users"]:
            self.assertEqual(str(user.get("password") or ""), "")

    def test_seeded_demo_users_can_log_in(self) -> None:
        if not self.seed_users:
            self.skipTest("Demo seed passwords are not configured")
        for email in ("vendor@demo.local", "vendor2@demo.local", "admin@demo.local"):
            with self.subTest(email=email):
                password = self.seed_users[email]["password"]
                response = self._login(email, password)
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.assertEqual(body["user"]["email"], email)
                self.assertEqual(body["user"]["role"], self.seed_users[email]["role"])
                _assert_no_secrets(self, response.text)

    def test_incorrect_password_is_rejected_and_increments_throttle(self) -> None:
        response = self._login(self.vendor_a_email, "wrong-password")
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertEqual(body["error"]["code"], "INVALID_CREDENTIALS")
        _assert_no_secrets(self, response.text)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT failed_login_count FROM users WHERE id = %s",
                    (self.vendor_a_user_id,),
                )
                row = cur.fetchone()
        self.assertGreaterEqual(row["failed_login_count"], 1)
        self._login(self.vendor_a_email, TEST_PASSWORD)

    def test_unknown_user_is_rejected(self) -> None:
        response = self._login("missing.user@test.local", TEST_PASSWORD)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "INVALID_CREDENTIALS")
        _assert_no_secrets(self, response.text)

    def test_locked_account_cannot_log_in(self) -> None:
        for _ in range(5):
            failed = self._login(self.vendor_b_email, "wrong-password")
            self.assertEqual(failed.status_code, 401)
        locked = self._login(self.vendor_b_email, TEST_PASSWORD)
        self.assertEqual(locked.status_code, 423)
        self.assertEqual(locked.json()["error"]["code"], "ACCOUNT_LOCKED")
        _assert_no_secrets(self, locked.text)

    def test_missing_token_is_rejected(self) -> None:
        response = self.client.get("/api/auth/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "UNAUTHORIZED")
        self.assertIn("error", response.json())

    def test_invalid_token_is_rejected(self) -> None:
        response = self.client.get("/api/auth/me", headers=self._auth_header("not-a-valid-token"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "TOKEN_INVALID")

    def test_expired_token_is_rejected(self) -> None:
        token = jwt.encode(
            {
                "sub": str(self.vendor_a_user_id),
                "role": "vendor",
                "vendor_id": str(self.vendor_a_id),
                "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
                "jti": str(uuid.uuid4()),
            },
            get_settings().jwt_secret,
            algorithm=JWT_ALGORITHM,
        )
        response = self.client.get("/api/auth/me", headers=self._auth_header(token))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "TOKEN_EXPIRED")

    def test_wrong_signing_algorithm_is_rejected(self) -> None:
        token = jwt.encode(
            {
                "sub": str(self.vendor_a_user_id),
                "role": "vendor",
                "vendor_id": str(self.vendor_a_id),
                "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
                "jti": str(uuid.uuid4()),
            },
            get_settings().jwt_secret,
            algorithm="HS512",
        )
        response = self.client.get("/api/auth/me", headers=self._auth_header(token))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "TOKEN_INVALID")

    def test_authenticated_user_retrieval_uses_database_role(self) -> None:
        token = jwt.encode(
            {
                "sub": str(self.vendor_a_user_id),
                "role": "admin",
                "vendor_id": None,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
                "jti": str(uuid.uuid4()),
            },
            get_settings().jwt_secret,
            algorithm=JWT_ALGORITHM,
        )
        response = self.client.get("/api/auth/me", headers=self._auth_header(token))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["email"], self.vendor_a_email)
        self.assertEqual(body["role"], "vendor")
        self.assertEqual(body["vendor_id"], str(self.vendor_a_id))
        _assert_no_secrets(self, response.text)

    def test_logout_requires_authentication(self) -> None:
        missing = self.client.post("/api/auth/logout")
        self.assertEqual(missing.status_code, 401)
        token = self._login_token(self.vendor_a_email, TEST_PASSWORD)
        response = self.client.post("/api/auth/logout", headers=self._auth_header(token))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True})

    def test_vendor_cannot_use_admin_guard(self) -> None:
        token = self._login_token(self.vendor_a_email, TEST_PASSWORD)
        response = self.client.get("/api/test/admin-only", headers=self._auth_header(token))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "FORBIDDEN")

    def test_vendor_can_access_own_record_only(self) -> None:
        token = self._login_token(self.vendor_a_email, TEST_PASSWORD)
        own = self.client.get(
            f"/api/test/vendors/{self.vendor_a_id}",
            headers=self._auth_header(token),
        )
        other = self.client.get(
            f"/api/test/vendors/{self.vendor_b_id}",
            headers=self._auth_header(token),
        )
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json()["vendor_id"], str(self.vendor_a_id))
        self.assertEqual(other.status_code, 403)
        self.assertEqual(other.json()["error"]["code"], "FORBIDDEN")

    def test_admin_guard_allows_admin_and_blocks_vendor_route(self) -> None:
        if not self.seed_users:
            self.skipTest("Demo seed passwords are not configured")
        admin = self.seed_users["admin@demo.local"]
        token = self._login_token("admin@demo.local", admin["password"])
        allowed = self.client.get("/api/test/admin-only", headers=self._auth_header(token))
        vendor_only = self.client.get("/api/test/vendor-only", headers=self._auth_header(token))
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["role"], "admin")
        self.assertEqual(vendor_only.status_code, 403)

    def test_login_rate_limit_returns_structured_error(self) -> None:
        last = None
        for _ in range(11):
            last = self._login("rate.limit@test.local", "wrong-password")
        self.assertIsNotNone(last)
        self.assertEqual(last.status_code, 429)
        self.assertEqual(last.json()["error"]["code"], "RATE_LIMITED")

    def test_password_hash_is_never_returned(self) -> None:
        login = self._login(self.vendor_a_email, TEST_PASSWORD)
        token = login.json()["access_token"]
        me = self.client.get("/api/auth/me", headers=self._auth_header(token))
        failed = self._login(self.vendor_a_email, "wrong-password")
        for response in (login, me, failed):
            _assert_no_secrets(self, response.text)
        self._login(self.vendor_a_email, TEST_PASSWORD)


if __name__ == "__main__":
    unittest.main()
