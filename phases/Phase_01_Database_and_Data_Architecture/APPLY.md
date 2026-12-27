# Phase 1 apply procedure

These steps apply the schema. They have **not** been executed in this workspace because no local PostgreSQL service, `psql`, Docker, or `DATABASE_URL` was available.

Missing credentials do not prove that a Supabase account or project does not exist.

## Prerequisites

1. A reachable PostgreSQL database, local or Supabase.
2. `DATABASE_URL` set in the environment. Do not commit the value.
3. Python packages verified on this machine: `psycopg==3.3.11`, `bcrypt==5.1.0`.

## Apply migrations

From the repository root:

```text
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py
```

The script applies `backend/migrations/001_*.sql` through `015_*.sql` in order. Use an empty database. Re-applying on an existing schema will fail.

If the server rejects `EXECUTE FUNCTION`, the Postgres version is older than 11. Change those trigger clauses to `EXECUTE PROCEDURE` and re-apply on an empty database.

## Seed demo data

```text
python backend/app/seed/seed_demo.py
```

This inserts:

- `vendor@demo.local`
- `vendor2@demo.local`
- `admin@demo.local`
- Apex Industrial Supplies Private Limited in `vendor_master`

Demo passwords live in `backend/app/seed/seed_config.example.json`. They are prototype credentials, not production secrets.

## Live tests

```text
python phases/Phase_01_Database_and_Data_Architecture/tests/test_schema_live.py
```

Do not claim successful database application until the apply script, seed script, and live tests have actually run.
