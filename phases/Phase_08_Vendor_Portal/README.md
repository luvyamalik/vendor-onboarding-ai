# Phase 08 — Vendor Portal

**Status:** Completed

This folder holds Phase 8 documentation, deliverable records, and phase-specific tests or results.

Vendor portal application code belongs in the central `frontend/` directory, not in this phase folder.

Acceptance evidence is in `ACCEPTANCE_REPORT.md` and `evidence/`.

## Current scope

The vendor portal screens are implemented from the VeriCorp design system and the reference images in `design/`, including `screens/correction-resubmission.png`:

- Vite + React + TypeScript + React Router
- Tailwind CSS configured with VeriCorp tokens
- Routes: `/login`, `/vendor/submit`, `/vendor/status`, `/vendor/resubmit`, `/vendor/history`
- API client using `VITE_API_BASE_URL`
- JWT login against the existing FastAPI auth contract
- Protected vendor routes
- Live submit, current status, history, detail, signed document URL, and resubmit flows
- Real per-file upload progress from `XMLHttpRequest`

Admin pages are out of scope for this phase.

## Closure contracts

Phase 8 closure added the approved vendor read contracts:

- Document reads include safe extraction status and masked extracted fields.
- Current and owned submission reads include owner-only `form_prefill`. History stays masked and omits prefill.
- Approved vendors cannot create a new submission or resubmit.
- Failed uploads retry through resubmit and create a new version.

Details are in `ACCEPTANCE_REPORT.md`.

## Local run

1. Set backend `CORS_ORIGINS=http://localhost:5173`.
2. Start FastAPI on port 8000. Do not start an unrestricted worker against the shared queue.
3. In `frontend/`, copy `.env.example` to `.env` and run `npm install` then `npm run dev`.

The MVP stores the JWT in `sessionStorage`. Any script on the frontend origin can read that token.
