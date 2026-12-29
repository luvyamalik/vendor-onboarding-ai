# Phase folders

Project-wide documents stay in the repository root:

- `ARCHITECTURE.md`
- `problem statement.md`
- `IMPLEMENTATION_ROADMAP.md`
- `IMPLEMENTATION_STATUS.md`
- `CURSOR_RULES.md`

Each implementation phase has its own folder named with the phase number and the work for that phase.

## What belongs where

Phase folders organise **phase-specific documentation, deliverables and tests**. They do not hold the running application.

| Location | Contents |
|---|---|
| Repository root | Project-wide architecture, roadmap, status, and rules |
| `backend/` | Central backend application code, migrations, and shared backend runtime files |
| `frontend/` | Central frontend application code |
| `phases/Phase_XX_.../` | Phase notes, reports, deliverable records, and phase-specific tests or test results |

Do not copy or split the backend or frontend into phase folders. When a phase changes application code, edit the central `backend/` or `frontend/` directories and record the work in the matching phase folder.

| Folder | Status |
|---|---|
| `Phase_00_Codebase_Audit_and_Technical_Baseline` | Completed |
| `Phase_01_Database_and_Data_Architecture` | Completed |
| `Phase_02_Backend_Foundation_and_API` | Completed |
| `Phase_03_Authentication_and_Authorization` | Completed |
| `Phase_04_Document_Upload_and_Storage` | Completed |
| `Phase_05_OCR_and_Document_Extraction` | Completed |
| `Phase_06_Validation_and_Decision_Engine` | Completed |
| `Phase_07_Background_Processing_and_Reliability` | Completed |
| `Phase_08_Vendor_Portal` | Completed |
| `Phase_09_Admin_Portal_and_Review_Operations` | Completed |
| `Phase_10_Security_Monitoring_and_Production_Deployment` | Blocked |
| `Phase_11_End_to_End_Testing_and_Production_Release` | Not Started |

Phase documentation, deliverable records, and phase tests belong in the matching folder. Application code stays in `backend/` and `frontend/`. Do not start a later phase until it is explicitly assigned.

Phase 7 remains Completed. Phase 8 is Completed: the vendor loop was verified in the browser against the real API and an allowlisted worker. Phase 9 is Completed: the admin portal reviews live cases, masks sensitive fields, records reviewer notes, and enforces architecture section 8.11. Phase 10 is Blocked: local security hardening and deploy files exist, but Docker, a separate Supabase target, and Render/Vercel access are missing.
