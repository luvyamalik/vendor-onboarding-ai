# Phase 1 test results

**Date:** 2026-12-27  
**Database application:** not executed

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
