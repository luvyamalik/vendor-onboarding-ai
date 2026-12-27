# Phase 01 — Database and Data Architecture

**Status:** Blocked

Migration files, seed assets, and offline validation are complete. The schema has **not** been applied to PostgreSQL or Supabase. Live constraint tests have **not** been executed.

This folder holds Phase 1 documentation, deliverable records, and database tests or test results.

Live schema files are in `backend/migrations/`. Seed code is in `backend/app/seed/`.

## Deliverables

- Ordered migrations `backend/migrations/001_extensions.sql` through `015_indexes.sql`
- Seed script `backend/app/seed/seed_demo.py`
- Demo seed config `backend/app/seed/seed_config.example.json`
- Env names in `backend/.env.example`
- Apply procedure in `APPLY.md`
- Offline validator and live test script in `tests/`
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

Phase 1 is not Completed. Roadmap testing requires a live database apply and constraint tests. Those steps are blocked until `DATABASE_URL` points at a reachable PostgreSQL database.

Do not start Phase 2 until Phase 1 is approved.
