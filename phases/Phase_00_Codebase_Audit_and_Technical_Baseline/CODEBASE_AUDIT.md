# Codebase Audit — Phase 0

**Audit date:** 2026-12-27  
**Phase:** 0 — Codebase Audit and Technical Baseline  
**Scope:** Inspect the repository and local toolchain. Do not implement application features.

This audit compares `ARCHITECTURE.md` with the actual repository. No secret values were read or printed.

---

## 1. Repository inventory

### 1.1 Root listing

At audit time, the repository root contained documentation files and no application directories. After the later phase-folder organisation, this audit lives in `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/`. The files present at audit time were:

| Path | Type | Role |
|---|---|---|
| `ARCHITECTURE.md` | Documentation | System design source of truth |
| `problem statement.md` | Documentation | Original problem brief |
| `IMPLEMENTATION_ROADMAP.md` | Documentation | 12-phase execution plan |
| `IMPLEMENTATION_STATUS.md` | Documentation | Live progress tracker |
| `CURSOR_RULES.md` | Documentation | Phase execution rules |
| `phases/Phase_00_Codebase_Audit_and_Technical_Baseline/CODEBASE_AUDIT.md` | Documentation | This Phase 0 audit |

### 1.2 Hidden files and folders

A forced recursive listing found:

- No `.git` directory
- No `.env`, `.env.development`, or `.env.demo`
- No `.gitignore`
- No `.cursor/` project rules folder
- No hidden application or config files

`git rev-parse --is-inside-work-tree` failed with: not a git repository.

### 1.3 Expected architecture paths that are absent

From `ARCHITECTURE.md` section 5.1, these are missing:

- `README.md`
- `backend/` including `Dockerfile`, `app/`, `migrations/`, `tests/`, `requirements.txt`, env examples
- `frontend/`
- `demo-docs/` including happy-path, edge-case, and regression packets

### 1.4 Application assets

| Asset | Present |
|---|---|
| Backend application code | No |
| Frontend application code | No |
| Database migrations | No |
| Tests | No |
| Deployment configuration | No |
| Seed data | No |
| Sample documents | No |
| Installed project dependencies | No |

Reusable assets today are documentation only.

---

## 2. Architecture-to-code mapping

Classification key:

- **Implemented:** present and matching the architecture
- **Partially implemented:** some pieces exist, but the component is incomplete
- **Missing:** required by architecture and not present
- **Broken:** present but failing or unusable

No application component is Implemented, Partially implemented, or Broken. Every runtime component is Missing because no application code exists.

### 2.1 Documentation and process

| Component | Classification | Evidence |
|---|---|---|
| Problem statement | Implemented | `problem statement.md` |
| Architecture blueprint | Implemented | `ARCHITECTURE.md` |
| Implementation roadmap | Implemented | `IMPLEMENTATION_ROADMAP.md` |
| Implementation status tracker | Implemented | `IMPLEMENTATION_STATUS.md` |
| Cursor phase rules | Implemented | `CURSOR_RULES.md` |
| README | Missing | Not in repository |

### 2.2 Frontend

| Component | Classification | Evidence |
|---|---|---|
| React + Vite + TypeScript app | Missing | No `frontend/` |
| Login page | Missing | |
| Vendor submit / status / resubmit / history | Missing | |
| Admin queue / case / vendors | Missing | |
| Shared UI components | Missing | |
| `VITE_API_BASE_URL` config | Missing | |

### 2.3 Backend API

| Component | Classification | Evidence |
|---|---|---|
| FastAPI app structure | Missing | No `backend/` |
| Config and env management | Missing | |
| Structured errors and logging | Missing | |
| Health endpoints | Missing | |
| Auth endpoints | Missing | |
| Vendor endpoints | Missing | |
| Admin endpoints | Missing | |
| Rate limiting | Missing | |
| Idempotency | Missing | |

### 2.4 Database

| Component | Classification | Evidence |
|---|---|---|
| `users` | Missing | No migrations or live schema in repo |
| `vendors` | Missing | |
| `vendor_master` | Missing | |
| `submissions` | Missing | |
| `documents` | Missing | |
| `processing_jobs` | Missing | |
| `extraction_runs` | Missing | |
| `extraction_pages` | Missing | |
| `extraction_fields` | Missing | |
| `validation_checks` | Missing | |
| `audit_events` | Missing | |
| `idempotency_keys` | Missing | |
| Ordered migrations `001`–`015` | Missing | |
| Seed data | Missing | |

Supabase itself was not contacted. Missing local credentials mean a live database could not be verified. Missing credentials do **not** prove that a Supabase account or project does not exist.

### 2.5 Storage, OCR, AI, validation, worker

| Component | Classification | Evidence |
|---|---|---|
| Supabase private storage integration | Missing | |
| Upload validation and cleanup | Missing | |
| PyMuPDF native PDF text | Missing | |
| `pypdfium2` rendering | Missing | |
| Tesseract OCR pipeline | Missing | |
| Groq interpretation and vision verification | Missing | |
| Evidence persistence | Missing | |
| Validation engine | Missing | |
| Decision engine | Missing | |
| Postgres worker | Missing | |
| Audit writer | Missing | |

### 2.6 Security, tests, deployment, demo data

| Component | Classification | Evidence |
|---|---|---|
| JWT auth and role guards | Missing | |
| File signature checks | Missing | |
| Ownership checks | Missing | |
| Unit / OCR / API / e2e tests | Missing | |
| Regression dataset | Missing | |
| Docker image with Tesseract | Missing | |
| Render / Vercel deploy config | Missing | |
| Demo document packets | Missing | |
| Four edge-case fixtures | Missing | |

### 2.7 Summary counts

| Classification | Count of mapped runtime/application components |
|---|---|
| Implemented | 0 application components; 5 process/docs files exist |
| Partially implemented | 0 |
| Missing | All architecture application, data, test, and deploy components |
| Broken | 0 |

Nothing is Broken because nothing runnable exists.

---

## 3. Technology and dependency readiness

Checks were executed on the local Windows machine. Project Python packages were **not** installed, per Phase 0 restrictions.

| Tool | Required by architecture | Verified result | Ready for |
|---|---|---|---|
| Python | 3.11+ | **Available.** Python 3.13.3 at `C:\Users\HP\AppData\Local\Programs\Python\Python313\python.exe` | Phase 1+ backend work |
| pip | Needed later to install backend deps | **Available.** pip 25.1.1 | Later phases |
| Node.js | Frontend | **Not available.** `node` not on PATH; common install paths absent; winget found no OpenJS.NodeJS package | Blocks Phase 8 |
| npm | Frontend | **Not available.** `npm` not on PATH | Blocks Phase 8 |
| Git | Version control | **CLI available.** git 2.56.1.windows.1. **Repository not initialized.** | Prerequisite before substantial implementation: initialise Git and create an initial commit |
| Tesseract | OCR, Phase 5+ | **Not available.** `tesseract` not on PATH; default install path `C:\Program Files\Tesseract-OCR\tesseract.exe` does not exist; winget found no tesseract-ocr.tesseract package | Blocks Phase 5 |
| Docker | Render deploy image | **Not available.** `docker` not on PATH | Blocks local Docker build in Phase 10 |
| supabase CLI | Optional | **Not found** | Not required if SQL is applied another way |
| render CLI | Optional | **Not found** | Needed only if CLI deploy is chosen |
| vercel CLI | Optional | **Not found** | Needed only if CLI deploy is chosen |

Python 3.13.3 satisfies the architecture minimum of 3.11+. That does **not** prove every planned package is compatible with Python 3.13.3.

No `backend/requirements.txt` or `frontend/package.json` exists, so project dependency installation has not started. Version pins must not be finalised until compatibility with the verified local Python version, and later the verified Node.js LTS version, has been checked.

### 3.1 Environment preparation plan

Complete these before substantial implementation:

1. Initialise a Git repository in this workspace and create an initial commit of the current documentation baseline. Do not commit secrets.
2. Install Node.js LTS and confirm `node --version` and `npm --version`. This is required before Phase 8 and Vercel work.
3. Install Tesseract with English language data before Phase 5.
4. Install Docker before local Phase 10 image builds.
5. Provide local environment credentials when a phase needs live services. Missing credentials are an access gap, not proof that the external account does not exist.
6. Before writing final `requirements.txt` or `package.json` pins, verify that each chosen package version installs and imports on the verified Python and Node.js versions.

---

## 4. External service requirements

Credential presence was checked by environment-variable **name only**. Values were not printed.

| Variable | Process/User/Machine |
|---|---|
| `DATABASE_URL` | UNSET |
| `SUPABASE_URL` | UNSET |
| `SUPABASE_SERVICE_ROLE_KEY` | UNSET |
| `SUPABASE_STORAGE_BUCKET` | UNSET |
| `GROQ_API_KEY` | UNSET |
| `GROQ_MODEL` | UNSET |
| `JWT_SECRET` | UNSET |
| `AUDIT_HASH_KEY` | UNSET |
| `TESSERACT_CMD` | UNSET |
| `TESSDATA_PREFIX` | UNSET |
| `RENDER_API_KEY` | UNSET |
| `VERCEL_TOKEN` | UNSET |

No `.env` files exist in the repository.

**Important:** missing environment credentials do not prove that Supabase, Groq, Render, or Vercel accounts do not exist. This audit only verified that the named variables are unset locally and that no `.env` files are present in the repository. Account existence remains unverified.

### 4.1 Supabase

Required later:

- Project with Postgres
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- Private bucket `vendor-docs`

**Verified status:** credentials are not present in the environment or repository. Account existence was not verified because no login or API call was made. Missing credentials do not prove that a Supabase account does not exist.

**Phase impact:** Phase 1 can complete migration-file development and offline validation without Supabase credentials. Offline validation means reviewing SQL order, syntax, and expected constraints without applying them to a live database. Phase 1 cannot claim successful database application, live constraint tests, or seed application until `DATABASE_URL` is provided and those steps are actually executed.

### 4.2 Groq

Required later:

- `GROQ_API_KEY`
- Model `qwen/qwen3.8-27b`

**Verified status:** `GROQ_API_KEY` is UNSET. Live Groq access was not tested. Missing credentials do not prove that a Groq account does not exist.

**Phase impact:** Blocks live extraction completion in Phase 5.

### 4.3 Render

Required later:

- Docker web service for FastAPI
- Worker service or co-located worker
- Backend env vars

**Verified status:** Render CLI not found. `RENDER_API_KEY` UNSET. Account existence not verified. Missing credentials do not prove that a Render account does not exist.

**Phase impact:** Blocks Phase 10 deploy.

### 4.4 Vercel

Required later:

- Frontend project
- `VITE_API_BASE_URL`

**Verified status:** Vercel CLI not found. `VERCEL_TOKEN` UNSET. Node/npm also missing. Account existence not verified. Missing credentials do not prove that a Vercel account does not exist.

**Phase impact:** Blocks Phase 8 local frontend and Phase 10 frontend deploy.

---

## 5. Architecture inconsistencies, risks, and blockers

### 5.1 Documented inconsistencies

These were already known and remain unresolved:

1. `ARCHITECTURE.md` section 14 still describes a three-day calendar. Execution now uses the 12-phase roadmap.
2. Architecture runtime order is upload → job → worker extract → validate. The roadmap implements extraction and validation as modules in Phases 5–6, then wires the worker in Phase 7.
3. Worker deploy can be a separate Render service or a co-located fallback. This is still undecided.

These are process/planning inconsistencies, not code defects.

### 5.2 Implementation risks

| Risk | Why it matters now |
|---|---|
| Empty codebase | Every later phase starts from zero |
| No Git repository | Substantial implementation should not start until Git is initialised and an initial commit exists |
| No Supabase credentials | Phase 1 can write and offline-validate migrations, but cannot claim successful database application |
| Tesseract missing | Phase 5 OCR cannot run locally |
| Node/npm missing | Install Node.js LTS before Phase 8 frontend work |
| Docker missing | Phase 10 image build cannot be verified locally |
| Groq key missing | Phase 5 live extraction cannot be verified |
| Python 3.13 vs pinned ecosystem | Python 3.13.3 meets the 3.11+ minimum, but dependency compatibility must be verified before version pins are finalised |
| OneDrive workspace path | Possible file-lock or sync issues later; not observed as a current failure |

### 5.3 Blockers

**Blockers for claiming a working system:** the entire application is missing.

**Prerequisite before substantial implementation:** initialise Git and create an initial commit of the documentation baseline.

**Blockers for starting Phase 1 migration-file development:** none, once the user assigns Phase 1. Migration files and offline validation can proceed without Supabase credentials.

**Blockers for claiming Phase 1 database application succeeded:** `DATABASE_URL` / Supabase Postgres access is unverified and currently unavailable in the environment. Phase 1 must not claim successful database application until apply and live tests have actually run.

**Blockers for later phases:** Tesseract, Node.js LTS / npm, Groq key, Docker, Render, Vercel. Missing local credentials do not prove those accounts are absent.

---

## 6. Baseline test definition

Phase 0 does not run application tests because no application exists.

Baseline checks executed:

1. Recursive repository listing, including hidden items
2. Git repository detection
3. Python, pip, Node, npm, Git, Tesseract, Docker version/availability checks
4. Common install-path checks for Node and Tesseract
5. Environment-variable presence checks without printing values

Future baseline test commands, once code exists:

```text
backend:  pytest
frontend: npm test   # after Node is installed and a test script exists
```

Those commands were **not** run in Phase 0.

---

## 7. Recommended Phase 1 starting structure

Phase 1 should create only database assets, not the API or UI. Schema files belong in the central `backend/` directory. Phase 1 notes and database test results belong in `phases/Phase_01_Database_and_Data_Architecture/`.

```text
Vendor_onboarding_AI/
  ARCHITECTURE.md
  problem statement.md
  IMPLEMENTATION_ROADMAP.md
  IMPLEMENTATION_STATUS.md
  CURSOR_RULES.md
  phases/
    Phase_00_Codebase_Audit_and_Technical_Baseline/
      CODEBASE_AUDIT.md
  backend/
    migrations/
      001_extensions.sql
      002_users.sql
      003_vendors.sql
      004_submissions.sql
      005_vendors_current_submission_fk.sql
      006_vendor_master.sql
      007_documents.sql
      008_processing_jobs.sql
      009_extraction_runs.sql
      010_extraction_pages.sql
      011_extraction_fields.sql
      012_validation_checks.sql
      013_audit_events.sql
      014_idempotency_keys.sql
      015_indexes.sql
    app/
      seed/
        seed_demo.py          # optional in Phase 1 if seed SQL is preferred
    .env.example              # names only, no secrets
```

Phase 1 must implement:

- `pgcrypto`
- All architecture tables
- Vendor lifecycle vs `vendor_master` separation
- Unique `(vendor_id, version)`
- Unique approved PAN, GSTIN, CIN
- Non-unique bank-account index
- One active job per submission
- Evidence uniqueness constraints
- Append-only `audit_events` trigger
- Seed users and Apex master vendor

Phase 1 must not implement FastAPI routes, OCR, portals, or deployment.

If `DATABASE_URL` is still missing when Phase 1 starts, Phase 1 may still complete migration-file development and offline validation. It must document the apply procedure and must not claim successful database application, live constraint tests, or seed application.

---

## 8. Phase 0 conclusion

The repository is a documentation-only baseline. Architecture is defined. Application code is entirely missing. Local Python and Git CLI are available. Node, npm, Tesseract, and Docker are not available. External service credentials are not present in the environment or repository. That credential gap does not prove the external accounts do not exist.

Before substantial implementation, initialise Git and create an initial commit. Install Node.js LTS before frontend work. Verify Python dependency compatibility before finalising version pins.

Phase 1 can begin only after the user explicitly assigns it. The first Phase 1 work is the ordered migration set under `backend/migrations/`. Phase 1 may finish migration files and offline validation without Supabase credentials, but it may not claim successful database application until a live apply has been executed.
