# Phase 09 — Admin Portal and Review Operations

**Status:** Completed

This folder holds Phase 9 documentation, deliverable records, and phase-specific tests or results.

Admin portal application code belongs in the central `frontend/` directory, with supporting APIs in `backend/`. Do not place that application code in this phase folder.

Acceptance evidence is in `ACCEPTANCE_REPORT.md`.

## Current scope

The admin portal screens are implemented from the VeriCorp design system and the reference images in `design/admin/`:

- Admin login and role-based routing
- Operations dashboard with live KPI cards
- Submission queue with search, status filters, and pagination
- Submission detail with document previews, masked extraction results, validation evidence, and audit timeline
- Approve, keep-pending, and reject workflows with a required reviewer note
- Sensitive-field reveal with a required reason, 60-second remask, and audit logging
- Audit history and vendor-master visibility
- Reprocess action for failed or stuck jobs

Live pages use FastAPI data. Mockup names, identifiers, and the Stitch Live/Loading/Empty/Error preview toggles were not copied into the app.

## Routes

- `/admin/dashboard`
- `/admin/queue`
- `/admin/submissions/:id`
- `/admin/submissions/:id/reveal`
- `/admin/audit`
- `/admin/vendors`
- `/admin/profile`

## Admin APIs

- `GET /api/admin/dashboard`
- `GET /api/admin/submissions`
- `GET /api/admin/submissions/{id}`
- `GET /api/admin/submissions/{id}/audit`
- `POST /api/admin/submissions/{id}/review`
- `POST /api/admin/submissions/{id}/reveal`
- `GET /api/admin/audit`
- `GET /api/admin/vendors`
- `GET /api/admin/documents/{id}/url`
- `POST /api/admin/submissions/{id}/reprocess`

All of these routes require an admin token. Sensitive identifiers are masked by default.

## Review rules

Approve, pending, and reject each require a reviewer note. Architecture section 8.11 non-overridable failures cannot be approved, including confirmed PAN/GSTIN/CIN duplicates and unreadable mandatory documents. Near-match name reviews can be approved with a note.

## Local run

1. Set backend `CORS_ORIGINS=http://localhost:5173`.
2. Start FastAPI on port 8000. Do not start an unrestricted worker against the shared queue.
3. In `frontend/`, copy `.env.example` to `.env` and run `npm install` then `npm run dev`.

The MVP stores the JWT in `sessionStorage`. Any script on the frontend origin can read that token.
