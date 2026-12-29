# Phase 1 apply procedure

These steps apply the schema. They were executed on 2026-12-27 against the Supabase database `postgres` on host `db.vobhdrkxjsuufhzojnlw.supabase.co`.

Missing credentials do not prove that a Supabase account or project does not exist.

## Prerequisites

1. A reachable PostgreSQL database, local or Supabase.
2. `DATABASE_URL` set in `backend/.env` or as an explicit process environment variable. Do not commit the value.
3. If the database password contains `@` or other reserved URL characters, encode them. For example, encode `@` as `%40`.
4. Python packages verified on this machine: `psycopg==3.3.11`, `python-dotenv==1.2.5`, `bcrypt==5.1.0`.

## Apply migrations

From the repository root:

```text
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py
```

The script loads `backend/.env` without overriding an explicitly supplied process `DATABASE_URL`. It then applies `backend/migrations/001_*.sql` through `015_*.sql` in order. Use an empty database. Re-applying on an existing schema will fail.

To verify environment loading without connecting to the database:

```text
python phases/Phase_01_Database_and_Data_Architecture/apply_migrations.py --check-env
```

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

`backend/app/seed/seed_config.example.json` contains no passwords. Set `SEED_VENDOR_PASSWORD`, `SEED_VENDOR2_PASSWORD`, and `SEED_ADMIN_PASSWORD`, or create untracked `backend/app/seed/seed_config.json`, before seeding. Each password must be at least 12 characters, must not be a weak or placeholder value, and all three must be different.

## Live tests

```text
python phases/Phase_01_Database_and_Data_Architecture/tests/test_schema_live.py
```

The apply script, seed script, and live tests were executed on 2026-12-27. See `TEST_RESULTS.md`.

`seed_demo.py` loads `backend/.env` for development, or `backend/.env.demo` with `--demo`. It still requires configured seed passwords and will not read passwords from the committed example file. `test_schema_live.py` reads `DATABASE_URL` from the process environment. Load `backend/.env` first if the variable is not already set.
