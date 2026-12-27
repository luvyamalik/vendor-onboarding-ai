# Cursor Rules — Vendor Onboarding AI

These rules govern implementation work in this repository. Follow them on every assigned phase.

## Required reading before work

Before starting any implementation session, read:

1. `ARCHITECTURE.md`
2. `IMPLEMENTATION_ROADMAP.md`
3. `IMPLEMENTATION_STATUS.md`
4. This file

`ARCHITECTURE.md` is the source of truth for system design.  
`IMPLEMENTATION_ROADMAP.md` is the source of truth for phase order and completion gates.  
`IMPLEMENTATION_STATUS.md` is the source of truth for current progress.

## Development rules

1. Work on only one explicitly assigned phase at a time.
2. Never automatically begin the next phase.
3. Read `ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md` and `IMPLEMENTATION_STATUS.md` before starting work.
4. Inspect existing code before creating or replacing files.
5. Reuse working implementations wherever possible.
6. Follow the architecture unless a genuine contradiction is identified. Document it before proposing a change.
7. Do not introduce unnecessary dependencies or technologies.
8. Do not use mock data or placeholder implementations to claim production readiness.
9. Write and execute appropriate tests for every phase.
10. Never mark a phase complete without satisfying its acceptance criteria.
11. Update `IMPLEMENTATION_STATUS.md` after every phase or implementation session.
12. Document unresolved issues instead of silently ignoring them.
13. Keep application code in the central `backend/` and `frontend/` directories. Use phase folders only for phase-specific documentation, deliverables and tests.

## Additional constraints

- Do not redesign the architecture unless the user approves a documented contradiction.
- Do not add Redis, Celery, Kubernetes, or other infrastructure that `ARCHITECTURE.md` excludes.
- Do not commit secrets. Use env examples and local `.env` files that stay untracked.
- Do not overwrite `ARCHITECTURE.md` or `problem statement.md` unless the user explicitly asks.
- Fixture extraction mode may support tests and demo fallback. It does not prove live OCR/Groq readiness.
- If a previous phase is not Completed, stop and report the blocker unless the user explicitly overrides that gate.
- Do not move or duplicate backend or frontend application code into phase folders.

## Execution protocol for every assigned phase

When the user instructs Cursor to implement a phase, follow this process exactly.

### Step 1 — Inspect

- Read the architecture and relevant existing code.
- Identify dependencies and files affected.
- Check the previous phase's completion status.
- Confirm the assigned phase matches `IMPLEMENTATION_STATUS.md`.

### Step 2 — Plan

- Break the phase into small implementation tasks.
- Identify risks and dependencies.
- Define the tests required.

### Step 3 — Implement

- Implement only the assigned phase.
- Avoid unrelated refactoring.
- Maintain compatibility with completed phases.

### Step 4 — Verify

- Run relevant unit, integration and regression tests.
- Fix failures caused by the implementation.
- Report any external configuration or manual steps still required.

### Step 5 — Document

- Update implementation status.
- Record files modified.
- Record tests and actual results.
- List outstanding issues.

### Step 6 — Stop

- Do not start the next phase.
- Wait for explicit instruction.

## Status update requirements

After each session, `IMPLEMENTATION_STATUS.md` must record:

- Phase status
- Tasks completed
- Tasks pending
- Known issues
- Tests executed and actual results
- Files created or modified
- Dependencies or blockers
- Date of last update

If tests were not run, say so. Do not invent pass results.

## Completion rule

A phase is Completed only when:

- Deliverables exist
- Acceptance criteria are met
- Required tests were executed
- Outstanding issues are documented
- The user can start the next phase only by explicit assignment
