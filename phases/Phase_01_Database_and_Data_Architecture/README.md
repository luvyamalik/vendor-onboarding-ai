# Phase 01 — Database and Data Architecture

**Status:** Completed

Migrations `001`–`015` are applied on the target Supabase database. Demo users and Apex `vendor_master` are seeded. Live constraint and audit tests passed.

This folder holds Phase 1 documentation, deliverable records, and database tests or test results.

Live schema files are in `backend/migrations/`. Seed code is in `backend/app/seed/`.

## Deliverables

- Ordered migrations `backend/migrations/001_extensions.sql` through `015_indexes.sql`
- Seed script `backend/app/seed/seed_demo.py`
- Demo seed config `backend/app/seed/seed_config.example.json` with empty password placeholders
- Env names in `backend/.env.example`
- Apply procedure in `APPLY.md`
- Migration runner `apply_migrations.py`, which loads `backend/.env` and preserves a process `DATABASE_URL`
- Phase 1 runner pins in `backend/requirements.txt`
- Offline validator, env-loading tests, and live test script in `tests/`
- Actual results in `TEST_RESULTS.md`

## What the schema implements

- `vendors` lifecycle rows separate from approved `vendor_master` identity
- Immutable submission snapshots and unique `(vendor_id, version)`
- Unique approved PAN, GSTIN, and CIN
- Non-unique `bank_account_number` index
- One active `queued` or `running` job per submission
- Evidence uniqueness constraints
- Append-only `audit_events` with `dedupe_key`
- Demo users and Apex master vendor seed definitions

## Acceptance

Phase 1 is Completed. Do not start Phase 2 until it is explicitly assigned.
