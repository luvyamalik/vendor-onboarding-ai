"""Verify migration-runner environment loading without connecting to Postgres."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RUNNER_PATH = ROOT / "phases" / "Phase_01_Database_and_Data_Architecture" / "apply_migrations.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("apply_migrations", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class EnvLoadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = load_runner()
        self.original_url = os.environ.get("DATABASE_URL")
        self.original_ref = os.environ.get("DEVELOPMENT_SUPABASE_PROJECT_REF")
        self.original_host = os.environ.get("DEVELOPMENT_DATABASE_HOST")

    def tearDown(self) -> None:
        if self.original_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.original_url
        for key, original in (
            ("DEVELOPMENT_SUPABASE_PROJECT_REF", self.original_ref),
            ("DEVELOPMENT_DATABASE_HOST", self.original_host),
        ):
            if original is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original

    def test_migration_order_is_numeric_and_includes_016(self) -> None:
        names = [path.name for path in self.runner.migration_files()]
        self.assertGreaterEqual(len(names), 16)
        self.assertEqual(names[0], "001_extensions.sql")
        self.assertEqual(names[14], "015_indexes.sql")
        self.assertEqual(names[15], "016_worker_heartbeats.sql")
        self.assertEqual(names, sorted(names))

    def test_loads_database_url_from_env_file_when_process_unset(self) -> None:
        os.environ.pop("DATABASE_URL", None)
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("DATABASE_URL=postgresql://example.invalid:5432/postgres\n", encoding="utf-8")
            with patch.object(self.runner, "ENV_PATH", env_path):
                value = self.runner.resolve_database_url()
        self.assertEqual(value, "postgresql://example.invalid:5432/postgres")

    def test_process_environment_overrides_env_file(self) -> None:
        os.environ["DATABASE_URL"] = "postgresql://process.example.invalid:5432/postgres"
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("DATABASE_URL=postgresql://file.example.invalid:5432/postgres\n", encoding="utf-8")
            with patch.object(self.runner, "ENV_PATH", env_path):
                value = self.runner.resolve_database_url()
        self.assertEqual(value, "postgresql://process.example.invalid:5432/postgres")

    def test_missing_database_url_returns_clear_error(self) -> None:
        os.environ.pop("DATABASE_URL", None)
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / ".env"
            with patch.object(self.runner, "ENV_PATH", missing):
                with patch.object(sys, "stderr"):
                    code = self.runner.main(["--check-env"])
        self.assertEqual(code, 2)

    def test_check_env_does_not_connect(self) -> None:
        os.environ["DATABASE_URL"] = "postgresql://example.invalid:5432/postgres"
        with patch.object(self.runner.psycopg, "connect") as connect:
            code = self.runner.main(["--check-env"])
        self.assertEqual(code, 0)
        connect.assert_not_called()

    def test_demo_check_env_requires_configured_development_project(self) -> None:
        os.environ["DATABASE_URL"] = "postgresql://postgres:example@db.demoprojectref0001.supabase.co:5432/postgres"
        original_ref = os.environ.get("DEVELOPMENT_SUPABASE_PROJECT_REF")
        original_host = os.environ.get("DEVELOPMENT_DATABASE_HOST")
        os.environ.pop("DEVELOPMENT_SUPABASE_PROJECT_REF", None)
        os.environ.pop("DEVELOPMENT_DATABASE_HOST", None)
        try:
            with patch.object(self.runner, "load_environment"):
                with self.assertRaises(SystemExit) as raised:
                    self.runner.main(["--demo", "--check-env"])
            self.assertIn("DEVELOPMENT_SUPABASE_PROJECT_REF", str(raised.exception))
        finally:
            if original_ref is None:
                os.environ.pop("DEVELOPMENT_SUPABASE_PROJECT_REF", None)
            else:
                os.environ["DEVELOPMENT_SUPABASE_PROJECT_REF"] = original_ref
            if original_host is None:
                os.environ.pop("DEVELOPMENT_DATABASE_HOST", None)
            else:
                os.environ["DEVELOPMENT_DATABASE_HOST"] = original_host

    def test_demo_check_env_refuses_configured_development_project(self) -> None:
        os.environ["DATABASE_URL"] = (
            "postgresql://postgres:example@db.devprojectref000001.supabase.co:5432/postgres"
        )
        os.environ["DEVELOPMENT_SUPABASE_PROJECT_REF"] = "devprojectref000001"
        os.environ["DEVELOPMENT_DATABASE_HOST"] = "db.devprojectref000001.supabase.co"
        with patch.object(self.runner, "load_environment"):
            with patch.object(self.runner.psycopg, "connect") as connect:
                with self.assertRaises(SystemExit) as raised:
                    self.runner.main(["--demo", "--check-env"])
        self.assertIn("development Supabase project", str(raised.exception))
        connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
