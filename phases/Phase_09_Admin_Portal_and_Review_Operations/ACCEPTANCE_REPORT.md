# Phase 9 Admin Portal Acceptance Report

**Test date:** 2026-12-29  
**Environment:** Local development. `APP_ENV=development`. API `http://127.0.0.1:8000`. Portal `http://localhost:5173`. Database host `db.vobhdrkxjsuufhzojnlw.supabase.co`, database `postgres`.  
**Result:** Admin review operations work against real API data. Isolated Phase 9 tests passed. Browser checks covered login, dashboard, queue, processed-case evidence, keep-pending, masked reveal controls, audit history, vendor-route blocking, and a 390px layout.

Sensitive values are omitted. Identifiers below are submission IDs and masked references only.

## Safety and isolation

The unrestricted worker was not started. Protected submissions were not modified:

| Submission | Status after Phase 9 | Decision |
|---|---|---|
| `7c039864-246a-4e42-b2b4-4c564bd481fa` | `queued` | `null` |
| `fbcd01cf-55e7-496a-99e7-640e433f8c05` | `queued` | `null` |

Phase 9 automated tests insert isolated `@test.local` rows. They do not claim or process the shared queued jobs. The browser keep-pending action used isolated submission `82a906bb-6fad-4b72-8ded-f2d2cc2cd208`. The processed Phase 8 case `ad6127f8-f8b6-4192-814c-450014b93e12` was opened read-only.

## Design references

- `design/admin/dashboard.png`
- `design/admin/submission-queue.png`
- `design/admin/submission-detail.png`
- `design/admin/sensitive-reveal.png`

## API endpoints exercised

- `POST /api/auth/login`
- `GET /api/auth/me`
- `GET /api/admin/dashboard`
- `GET /api/admin/submissions`
- `GET /api/admin/submissions/{id}`
- `GET /api/admin/submissions/{id}/audit`
- `POST /api/admin/submissions/{id}/review`
- `POST /api/admin/submissions/{id}/reveal`
- `GET /api/admin/audit`
- `GET /api/admin/vendors`
- `GET /api/admin/documents/{id}/url`

## Automated tests

Phase 9 tests in `backend/tests/test_admin.py`: 12 ran, OK.

Covered:

- Vendor token receives 403 on admin APIs.
- Unauthenticated admin routes receive 401.
- Queue masks PAN and supports search, filter, pagination, and display-ID search.
- Detail masks PAN, GSTIN, CIN, and account number.
- Reveal requires a reason and writes `sensitive_unmasked` without storing the revealed value.
- Review requires a note.
- Near-match name can be approved with a note and writes `vendor_master` with `approved_by=admin`.
- Confirmed duplicate cannot be approved.
- Unreadable mandatory document cannot be approved.
- Keep pending and reject succeed with a note.
- Dashboard and audit use live counts; audit search matches display IDs.
- Protected demo submission remains queued.

Frontend production build: `npm run build` passed.

Full backend suite: 170 ran, OK. The first full run had one validation persistence failure (`pending` instead of `approved`); the isolated re-run and the subsequent full suite both passed. That test generates PAN values from a 10,000-value space and can collide with leftover `vendor_master` rows.

## Browser verification

**Admin login.** `admin@demo.local` landed on `/admin/dashboard` with live KPI counts from the API.

**Queue.** `/admin/queue` loaded real rows, masked PANs, pending filter, and pagination. Search by isolated company name returned the matching Review row.

**Processed case.** `/admin/submissions/ad6127f8-f8b6-4192-814c-450014b93e12` showed masked company identifiers, four stored documents, a signed PDF preview, masked original and normalized extraction rows, validation checks, engine decision, and the audit timeline. Review actions stayed unavailable because the case is already approved.

**Four edge cases and happy path.** Admin opened these existing cases read-only. No review action was submitted on them.

| Case | Submission | Observed result |
|---|---|---|
| Happy path | `ad6127f8-f8b6-4192-814c-450014b93e12` | Approved; masked evidence and audit timeline visible |
| Bank-name near match | `11c58bdd-936c-4aab-9ba0-1dc22c165b14` | Pending; `NAME_BANK_VS_LEGAL` needs review; original and normalized names shown; review actions available after a note |
| Duplicate vendor | `83565abc-b2bd-40d7-8c68-045db481aab9` | Rejected; `DUPLICATE_CONFIRMED`; approval locked |
| Mismatched tax identity | `9ec41916-3642-4099-852d-0c105278b6fd` | Rejected; `GSTIN_EMBEDDED_PAN_MATCH` and `PAN_FORM_VS_CARD`; approval locked |
| Unreadable documents | `e1be665e-12a3-470e-9153-244d1de677b0` | Pending; `DOCUMENT_UNREADABLE`; approval locked |

**Keep pending.** Isolated case `82a906bb-6fad-4b72-8ded-f2d2cc2cd208` required a reviewer note. After Keep Pending, decision source became `admin` and the timeline recorded `admin_reviewed` and `decision_made`.

**Reveal page.** `/admin/submissions/82a906bb-6fad-4b72-8ded-f2d2cc2cd208/reveal` showed masked account `•••• •••• 0638` and masked PAN, a required reason, and an empty sensitive-access log. The live Reveal click was not submitted in the browser. Backend tests cover the reveal response, 60-second expiry contract, and audit write without storing secrets.

**Audit history.** `/admin/audit` loaded live events. Search `SUB-82A906BB` returned the two keep-pending events with masked payload identifiers.

**Authorization.** Vendor login as `vendor@demo.local` reached `/vendor/status`. Opening `/admin/dashboard` showed `Admin access is required.`

**Responsive.** At 390px the queue used a Menu drawer, stacked cards, and masked PANs.

## Override rules

Architecture section 8.11 is enforced in `backend/app/services/admin.py`. Approve is blocked for confirmed duplicates, unreadable or mismatched documents, extraction failure, identifier format/checksum failures, masked-only bank proof, already-approved vendors, confident identity mismatches, and missing mandatory form or document checks. Near-match and other overridable reviews can be approved with a note.

## Residual notes

- Isolated Phase 9 test rows remain in the shared development database.
- Earlier phases still leave synthetic queued jobs. Those jobs were not processed.
- The live browser reveal of full account number and PAN was not clicked. The masked reveal page and backend reveal tests were verified.
- `sessionStorage` JWT storage remains an MVP XSS limitation.
- Phase 10 was not started.
