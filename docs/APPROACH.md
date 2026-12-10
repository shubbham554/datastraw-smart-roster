# Approach note

Datastraw's roster planner treats client demand and employee availability as separate inputs. A brand process defines when it operates, its minimum headcount and its share of each shift block. An allocation supplies a list of qualified people. This handles both a brand with one dedicated employee covering multiple processes and a pooled process requiring multiple staff at the same time.

Next.js provides the planner and an API proxy. FastAPI validates configuration and persists roster drafts, publish status and change events through SQLAlchemy. PostgreSQL is the deployment database, and SQLite offers the same local workflows. CP-SAT gives mandatory coverage precedence over preferences, while a separate validator rechecks saved and proposed rosters. Changes commit with a revision check so a stale solve cannot overwrite a newer edit.

A leave or coverage rule change immediately exposes affected assignments and coverage gaps. The manager can preview a direct replacement or repair a selected date range while carrying forward assignments on other days. This prioritizes a reviewable operational workflow and explicit shortages. The first production extensions would be cross-month weekly limits and history for published versions.
