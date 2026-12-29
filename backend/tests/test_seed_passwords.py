"""Seed password validation tests. These tests never print password values."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.seed import seed_demo  # noqa: E402
from app.seed.seed_demo import (  # noqa: E402
    PASSWORD_ENV_BY_EMAIL,
    SeedPasswordError,
    load_config,
    load_seed_users,
)

VALID_PASSWORDS = {
    "SEED_VENDOR_PASSWORD": "VendorSeed#12",
    "SEED_VENDOR2_PASSWORD": "Vendor2Seed#12",
    "SEED_ADMIN_PASSWORD": "AdminSeed#123",
}


class SeedPasswordValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._saved = {name: os.environ.get(name) for name in PASSWORD_ENV_BY_EMAIL.values()}
        for name in PASSWORD_ENV_BY_EMAIL.values():
            os.environ.pop(name, None)
        self._tempdir = tempfile.TemporaryDirectory()
        self._local_config = Path(self._tempdir.name) / "seed_config.json"
        self._local_patch = patch.object(seed_demo, "LOCAL_CONFIG_PATH", self._local_config)
        self._local_patch.start()

    def tearDown(self) -> None:
        self._local_patch.stop()
        self._tempdir.cleanup()
        for name, value in self._saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _set_passwords(self, values: dict[str, str]) -> None:
        for name in PASSWORD_ENV_BY_EMAIL.values():
            os.environ.pop(name, None)
        for name, value in values.items():
            os.environ[name] = value

    def _assert_error_hides_passwords(self, error: SeedPasswordError, passwords: list[str]) -> None:
        message = str(error)
        for password in passwords:
            if password:
                self.assertNotIn(password, message)

    def test_short_password_is_rejected(self) -> None:
        short = "Short#1"
        values = dict(VALID_PASSWORDS)
        values["SEED_VENDOR_PASSWORD"] = short
        self._set_passwords(values)
        with self.assertRaises(SeedPasswordError) as raised:
            load_config()
        self.assertIn("SEED_VENDOR_PASSWORD must be at least 12 characters", str(raised.exception))
        self._assert_error_hides_passwords(raised.exception, [short, *values.values()])

    def test_weak_password_is_rejected(self) -> None:
        weak = "password1234"
        values = dict(VALID_PASSWORDS)
        values["SEED_ADMIN_PASSWORD"] = weak
        self._set_passwords(values)
        with self.assertRaises(SeedPasswordError) as raised:
            load_config()
        self.assertIn("SEED_ADMIN_PASSWORD is a weak or placeholder value", str(raised.exception))
        self._assert_error_hides_passwords(raised.exception, [weak, *values.values()])

    def test_placeholder_password_is_rejected(self) -> None:
        placeholder = "<demo-password>"
        values = dict(VALID_PASSWORDS)
        values["SEED_VENDOR2_PASSWORD"] = placeholder
        self._set_passwords(values)
        with self.assertRaises(SeedPasswordError) as raised:
            load_config()
        self.assertIn("SEED_VENDOR2_PASSWORD is a weak or placeholder value", str(raised.exception))
        self._assert_error_hides_passwords(raised.exception, [placeholder, *values.values()])

    def test_duplicate_passwords_are_rejected(self) -> None:
        duplicate = "SharedSeed#12"
        values = {
            "SEED_VENDOR_PASSWORD": duplicate,
            "SEED_VENDOR2_PASSWORD": duplicate,
            "SEED_ADMIN_PASSWORD": "AdminSeed#123",
        }
        self._set_passwords(values)
        with self.assertRaises(SeedPasswordError) as raised:
            load_config()
        self.assertIn("Demo seed passwords must all be different", str(raised.exception))
        self._assert_error_hides_passwords(raised.exception, list(values.values()))

    def test_valid_environment_passwords_are_accepted(self) -> None:
        self._set_passwords(VALID_PASSWORDS)
        users = load_seed_users()
        self.assertEqual(users["vendor@demo.local"]["password"], VALID_PASSWORDS["SEED_VENDOR_PASSWORD"])
        self.assertEqual(users["vendor2@demo.local"]["password"], VALID_PASSWORDS["SEED_VENDOR2_PASSWORD"])
        self.assertEqual(users["admin@demo.local"]["password"], VALID_PASSWORDS["SEED_ADMIN_PASSWORD"])

    def test_valid_local_config_passwords_are_accepted(self) -> None:
        payload = {
            "users": [
                {"email": "vendor@demo.local", "password": VALID_PASSWORDS["SEED_VENDOR_PASSWORD"]},
                {"email": "vendor2@demo.local", "password": VALID_PASSWORDS["SEED_VENDOR2_PASSWORD"]},
                {"email": "admin@demo.local", "password": VALID_PASSWORDS["SEED_ADMIN_PASSWORD"]},
            ]
        }
        self._local_config.write_text(json.dumps(payload), encoding="utf-8")
        users = load_seed_users()
        self.assertEqual(users["vendor@demo.local"]["password"], VALID_PASSWORDS["SEED_VENDOR_PASSWORD"])
        self.assertEqual(users["admin@demo.local"]["password"], VALID_PASSWORDS["SEED_ADMIN_PASSWORD"])

    def test_environment_passwords_override_local_config(self) -> None:
        payload = {
            "users": [
                {"email": "vendor@demo.local", "password": "LocalVendor#12"},
                {"email": "vendor2@demo.local", "password": "LocalVendor2#1"},
                {"email": "admin@demo.local", "password": "LocalAdmin#123"},
            ]
        }
        self._local_config.write_text(json.dumps(payload), encoding="utf-8")
        self._set_passwords(VALID_PASSWORDS)
        users = load_seed_users()
        self.assertEqual(users["vendor@demo.local"]["password"], VALID_PASSWORDS["SEED_VENDOR_PASSWORD"])
        self.assertEqual(users["admin@demo.local"]["password"], VALID_PASSWORDS["SEED_ADMIN_PASSWORD"])


if __name__ == "__main__":
    unittest.main()
