# Phase 1 test results

**Date:** 2026-12-27  
**Database application:** executed

## Environment at test time

| Check | Result |
|---|---|
| Git repository | Not initialized |
| Python | 3.13.3 |
| `psql` | Not found |
| Local PostgreSQL install paths | Not present |
| Port 5432 listener | None |
| Docker | Not found |
| `DATABASE_URL` | UNSET |
| `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` | UNSET |
| Missing credentials prove accounts do not exist | No |

Python packages verified on 3.13.3 before use:

| Package | Version | Result |
|---|---|---|
| `pglast` | 8.9 | Installed and imported; used for offline PostgreSQL parse |
| `psycopg` / `psycopg-binary` | 3.3.11 | Installed and imported |
| `bcrypt` | 5.1.0 | Installed; hash and verify succeeded |
| `python-dotenv` | 1.2.5 | Installed and imported on Python 3.13.3 |

These Phase 1 pins are tooling pins only. The full application `requirements.txt` is not finalised in this phase.

## Offline tests executed

Command:

```text
python phases/Phase_01_Database_and_Data_Architecture/tests/validate_offline.py
```

Result: **PASS**

- Migration files `001`–`015` exist in the required order
- Each file parsed with `pglast`
- Required tables, unique constraints, non-unique bank-account index, active-job index, audit trigger, and section 4.16 indexes are present in SQL
- `vendors` does not store approved identity columns
- Seed emails and Apex identifiers match the documented demo values
- Apex GSTIN checksum recalculated as `F`

Commands without a database:

| Command | Result |
|---|---|
| `python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py` | Exit 2. Migrations were not applied. |
| `python backend/app/seed/seed_demo.py` | Exit 2. Seed data was not applied. |
| `python phases/Phase_01_Database_and_Data_Architecture/tests/test_schema_live.py` | Exit 2. Live schema tests were not executed. |
| `python -m py_compile` on Phase 1 Python files | Succeeded |

## Live tests not executed

These roadmap tests require a live PostgreSQL apply and were **not** run:

- Migrations apply cleanly in order on an empty database
- Duplicate `(vendor_id, version)` is rejected
- Duplicate approved PAN/GSTIN/CIN is rejected
- Duplicate approved bank account numbers are allowed
- `UPDATE`/`DELETE` on `audit_events` fails
- Two active jobs for one submission are rejected
- Seed users and Apex `vendor_master` insert successfully

Do not treat the offline parse as a successful database application.

## 2026-12-27 connection pre-check

Migrations were not applied. Seed scripts were not run. The database was not modified.

| Check | Result |
|---|---|
| `backend/.env` exists | Yes |
| `DATABASE_URL` nonempty | Yes; value not printed |
| Git ignores `backend/.env` | Yes |
| Connection with stored `DATABASE_URL` | Failed. Password contains an unencoded `@`, so the host was parsed incorrectly. |
| Read-only diagnostic after encoding `@` as `%40` | Succeeded |
| Connected host | `db.ccwsxkslkbksssvyxnqd.supabase.co` |
| Connected database | `postgres` |
| PostgreSQL version | 17.12 |
| Application tables in `public` | None |
| Project migration history | None |
| Supabase internal tables | Present in `auth`, `storage`, `realtime`, `vault` |
| `pgcrypto` extension | Already installed |

The stored URL is not safe to use for apply until the password `@` is encoded as `%40`. After that correction, the `public` schema has no application tables, so initialisation can proceed on approval.

## 2026-12-27 migration-runner environment loading

Migrations were not applied. Seed scripts were not run. The database was not contacted by these tests.

| Check | Result |
|---|---|
| `python -m unittest phases.Phase_01_Database_and_Data_Architecture.tests.test_env_loading` | 5 tests, OK |
| Loads `DATABASE_URL` from a `.env` file when process env is unset | Pass |
| Explicit process `DATABASE_URL` overrides `.env` | Pass |
| Missing `DATABASE_URL` returns exit 2 | Pass |
| `--check-env` does not call `psycopg.connect` | Pass |
| Migration order remains `001`–`015` | Pass |
| `python apply_migrations.py --check-env` with process `DATABASE_URL` unset | Exit 0. Printed `DATABASE_URL is set.` Value was not printed. Loaded from `backend/.env`. |

SQL migration files were not changed.

## 2026-12-27 final pre-migration connection verification

Migrations were not applied. Seed scripts were not run.

| Check | Result |
|---|---|
| `apply_migrations.py --check-env` | Exit 0. `DATABASE_URL` loaded. Value not printed. |
| Migration files `001`–`015` in order | Yes |
| Connection using `DATABASE_URL` from `backend/.env` via runner loading | **Failed** |
| Failure reason | Password still contains an unencoded `@`; host resolution failed. Secret values not recorded. |
| PostgreSQL version / database name / public tables / migration history | Not re-checked live in this attempt because the connection failed |
| Database objects modified | No. Apply and seed were not run. |

The database is not ready for initialisation until `DATABASE_URL` is corrected and a successful read-only connection is repeated.

## 2026-12-27 Phase 1 resume connection check

Migrations were not applied. Seed scripts were not run. The database was not modified.

| Check | Result |
|---|---|
| `backend/.env` exists | Yes |
| `DATABASE_URL` nonempty | Yes; value not printed |
| Git ignores `backend/.env` | Yes |
| `apply_migrations.py --check-env` | Exit 0. `DATABASE_URL` loaded. Value not printed. |
| Migration files `001`–`015` in order | Yes |
| Connection using stored `DATABASE_URL` | **Failed**. Password still contains an unencoded `@`. |
| Diagnostic connection after encoding `@` as `%40` | **Failed**. Host `db.ccwsxkslkbksssvyxnqd.supabase.co` does not resolve (`NXDOMAIN`). |
| Project API host `ccwsxkslkbksssvyxnqd.supabase.co` | Also `NXDOMAIN` |
| Live public tables / migration history | Not re-checked; database unreachable |
| Database objects modified | No |

The database is not safe to initialise until a reachable `DATABASE_URL` is saved and a successful read-only connection confirms the target schema is empty.

## 2026-12-27 new Supabase Connect details

Migrations were not applied. Seed scripts were not run. `backend/.env` was not modified.

| Check | Result |
|---|---|
| Dashboard host | `db.vobhdrkxjsuufhzojnlw.supabase.co` |
| Dashboard port / database / user | `5432` / `postgres` / `postgres` |
| New host DNS | Resolved, IPv6 AAAA present |
| `.env` host | Still `db.ccwsxkslkbksssvyxnqd.supabase.co` |
| Read-only diagnostic to new host with stored password, `@` encoded | Reached Postgres. **Password authentication failed** for user `postgres`. |
| Live public tables / migration history | Not inspected; authentication did not succeed |
| Optional Agent Skills install | Not run |

The database is not safe to initialise until `backend/.env` contains the new project's connection string, with reserved password characters encoded, and a successful read-only check confirms the schema is empty.

## 2026-12-27 connection retry

Migrations were not applied. Seed scripts were not run. `backend/.env` was not modified.

| Check | Result |
|---|---|
| Saved `.env` last write | 2026-12-27 18:47 |
| Saved `.env` host | Still `db.ccwsxkslkbksssvyxnqd.supabase.co` |
| Saved password `@` encoded | No |
| Connection with saved `DATABASE_URL` | **Failed** |
| Live schema inspection | Not executed |

The retry used the file currently saved on disk. Unsaved editor changes are not visible to the migration runner.

## 2026-12-27 saved `.env` connection check

Migrations were not applied. Seed scripts were not run. The database was not modified.

| Check | Result |
|---|---|
| Saved `.env` last write | 2026-12-27 19:14 |
| `DATABASE_URL` nonempty | Yes; value not printed |
| Git ignores `backend/.env` | Yes |
| Host | `db.vobhdrkxjsuufhzojnlw.supabase.co` |
| Database | `postgres` |
| Connection with saved `DATABASE_URL` | **Succeeded** |
| PostgreSQL version | 17.12 |
| `public` tables | None |
| Application tables | None |
| Project migration history | None |
| Supabase internal migration tables | Present in `auth`, `realtime`, `storage` |
| `pgcrypto` | Already installed |

The `public` schema is empty of application objects, so the database is safe to initialise after user approval.

## 2026-12-27 live database application

Host `db.vobhdrkxjsuufhzojnlw.supabase.co`, database `postgres`. Credentials were not printed.

### Migrations

Command:

```text
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py
```

Result: **PASS**. Exit 0.

```text
Applying 001_extensions.sql
Applying 002_users.sql
Applying 003_vendors.sql
Applying 004_submissions.sql
Applying 005_vendors_current_submission_fk.sql
Applying 006_vendor_master.sql
Applying 007_documents.sql
Applying 008_processing_jobs.sql
Applying 009_extraction_runs.sql
Applying 010_extraction_pages.sql
Applying 011_extraction_fields.sql
Applying 012_validation_checks.sql
Applying 013_audit_events.sql
Applying 014_idempotency_keys.sql
Applying 015_indexes.sql
All 15 migrations applied.
```

### Schema verification

Result: **PASS**. `schema_verification_failures=0`.

| Check | Result |
|---|---|
| 12 application tables | PASS. `audit_events`, `documents`, `extraction_fields`, `extraction_pages`, `extraction_runs`, `idempotency_keys`, `processing_jobs`, `submissions`, `users`, `validation_checks`, `vendor_master`, `vendors` |
| Required foreign keys | PASS. Includes `users_vendor_id_fkey` and `vendors_current_submission_id_fkey` |
| Required indexes | PASS. Includes section 4.16 indexes |
| Unique approved PAN/GSTIN/CIN | PASS |
| Bank account index not unique | PASS |
| One active job unique index | PASS |
| Unique constraints | PASS. Includes `(vendor_id, version)`, evidence uniqueness, `audit_events.dedupe_key` |
| Audit trigger | PASS. `audit_events_no_update` covers `UPDATE` and `DELETE` |
| Other immutability triggers | PASS. submissions snapshot, `vendor_master`, documents |
| `vendors` has no approved identity columns | PASS |
| `pgcrypto` | PASS |

### Seed

`seed_demo.py` was run after loading `backend/.env`, because the seed script reads process `DATABASE_URL` only.

Result: **PASS**. Exit 0. `Seed completed: demo users and Apex vendor_master.`

| Check | Result |
|---|---|
| `vendor@demo.local` | Present, role `vendor`, bcrypt hash stored |
| `vendor2@demo.local` | Present, role `vendor`, bcrypt hash stored |
| `admin@demo.local` | Present, role `admin`, bcrypt hash stored |
| Apex legal name | `Apex Industrial Supplies Private Limited` |
| Apex PAN / GSTIN / CIN | `AABCA1234C` / `27AABCA1234C1ZF` / `U25190MH2018PTC123456` |
| `users` count | 3 |
| `vendor_master` count | 1 |

### Live constraint and audit tests

Command: live test script after loading `backend/.env`.

Result: **PASS**. `Live tests failed: 0`.

| Test | Result |
|---|---|
| required tables exist | PASS |
| unique approved PAN index | PASS |
| unique approved GSTIN index | PASS |
| unique approved CIN index | PASS |
| bank account index is not unique | PASS |
| duplicate `(vendor_id, version)` rejected | PASS |
| submission snapshot update rejected | PASS |
| second active job for one submission rejected | PASS |
| `audit_events` UPDATE rejected | PASS |
| `audit_events` DELETE rejected | PASS |
| duplicate approved PAN rejected | PASS |
| duplicate approved GSTIN rejected | PASS |
| duplicate approved CIN rejected | PASS |
| duplicate approved bank account allowed | PASS |

After the live tests, seed rows were still present: 3 users, 1 `vendor_master` row, Apex still present. Live test writes were rolled back.

Phase 1 acceptance criteria for schema, seed, and listed database tests are met.
