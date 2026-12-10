# Datastraw Smart Roster

A Next.js and FastAPI workspace for planning monthly client coverage. OR-Tools CP-SAT assigns qualified employees to brand processes. PostgreSQL stores workspace configuration, monthly rosters and audit events. SQLite provides a local fallback with no database setup.

## Run locally

Use Python 3.12 or newer and Node.js 22 or newer. Run the API and web app from two terminals.

**API · Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python -m uvicorn backend.api:app --port 8000
```

**API · macOS or Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements-dev.txt
.venv/bin/python -m uvicorn backend.api:app --port 8000
```

**Web · all platforms**

```bash
cd frontend
npm ci
npm run dev
```

Open [the roster workspace](http://localhost:3000). The API seeds the configuration on first start. The initial month is January 2027. Choose **Generate roster** to create the first draft. API reference is available in [FastAPI Swagger](http://127.0.0.1:8000/docs).

### PostgreSQL with Docker Compose

```bash
docker compose up --build
```

Open [the roster workspace](http://localhost:3000). Compose uses PostgreSQL 17 and a named data volume. When running directly against PostgreSQL, set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE` before starting FastAPI. For SQLite, leave `DATABASE_URL` unset. The default file is `datastraw.db` in the API process's working directory. Set `API_URL` in the Next.js process when FastAPI runs at another address. See [.env.example](.env.example).

## Use the planner

1. Generate a month. Review coverage and hard conflicts, then use **Publish** when both are clear.
2. Switch between **Company**, **Pod**, **Brand**, **Process**, and **Employee**. Brand and Process show eligible staffing against the daily minimum. Hover a cell for names, or filter to one date to display them. Company and Pod display employee schedules, and Pod shows the selected lead. Employee shows work, weekly offs, holiday restrictions, leave and comp-offs.
3. Click a covered or uncovered process-day to edit its team. **Validate edit** previews coverage and hard conflicts. A draft may contain gaps. The API rejects newly introduced hard assignment violations.
4. In **Configuration**, add or edit employees, pods, brands, processes, coverage rules, allocations, holidays and approved absences. Preview changes before saving. Remove dependent allocations, requirements or absences before deleting records they reference.
5. Add an Emergency leave entry for Aarav Mehta on January 5, 2027. Preview and save. Review the Juniper & Loom coverage gaps and available backups. Choose **Repair dates** to preview and apply a repair for January 5, preserving the other dates.
6. Use **Export CSV** for daily brand/process coverage. **Activity log** records committed edits, generation, repair and publication.

## Data and assumptions

- Fictional dataset with 35 employees, 25 brands, 5 pods and 5 process categories. Twenty brands have one primary employee for all processes, three have two primaries, and two have three. Backup eligibility is explicit and can span brands. Two brands have a shared process requiring two employees concurrently.
- A process has one operating calendar within a brand. It can open 365 days, close on public holidays, or close on Sundays and public holidays. A weekday override may adjust staffing or close that weekday with a zero minimum. An override applies only on days the calendar opens.
- Daily capacity uses AM and PM blocks. Full-day work consumes capacity in both. Each requirement uses a configurable percentage in its block, and each assigned person counts once toward that requirement. A person can serve two compatible or sufficiently small responsibilities on one date. Overnight shifts and exact start/end times fall outside this model.
- Fixed weekly offs, holiday availability, approved absences, capacity and weekly day limits are hard. Preferred offs are soft. An unscheduled day is idle. Weekly limits count unique working days in Monday–Sunday weeks within the selected calendar month. A week split across two months is evaluated within each month separately.
- A coverage gap is the explicit outcome when capacity or qualifications are insufficient. Recommendations cover direct substitutions among qualified allocations. Date repair can also rearrange employees already assigned on the target dates.
- Configuration edits revalidate existing rows and return published months to Draft. Published is an operational status and the activity log records change metadata. Full historical roster versions and individual user accounts are outside this submission.

## Assessment questions

### 1. How did you model employees, brands, processes, pods, and their relationships?

Pods have an optional employee lead from the same pod. Brands and employees each belong to a pod. A requirement links a brand to a process and defines the calendar, staffing levels, shift and workload. The allocation links a qualified employee to a requirement as a primary or backup. An assignment links an employee, a requirement and a date. SQLAlchemy stores validated configuration and schedules as JSON in separate workspace and monthly roster tables. A workspace revision protects commits from stale concurrent edits.

### 2. How does the system generate a roster and determine whether it satisfies the required constraints?

The API expands each open process into daily staffing demand. CP-SAT creates Boolean choices for eligible employees, enforces capacity and weekly limits, and minimizes uncovered headcount. Coverage dominates preferred days off and primary assignments. Date repair also favors existing assignments. A separate validation pass recomputes coverage and hard violations from the actual rows. A feasible time-limited solution can remain a draft with gaps. Publication requires every required process-day to be covered and every hard assignment check to pass.

### 3. How did you handle single-resource and multi-employee brands?

A dedicated employee can hold several requirements for the brand and work each compatible block. For multi-employee brands, individual allocations specify who can do each process, so another employee on the same brand counts only when qualified and scheduled. A shared process counts distinct employees against its own minimum headcount. The same solver handles both staffing patterns.

### 4. What happens when an employee manages all processes for a brand but is unavailable?

Saving the absence revalidates all assignments for the employee on the affected dates. The dashboard flags each invalid assignment and the resulting gaps. The manager can choose a ranked qualified backup or preview repair for the relevant dates. If a direct backup lacks capacity, repair can rearrange the selected dates. Any unresolved gap remains visible and blocks publication.

### 5. How does the system handle conflicting requirements or insufficient staffing?

Hard rules exclude unqualified, unavailable, overloaded or over-limit assignments. The solver can leave demand unfilled and the validator shows the required and covered headcount by process and date. Preferred off overrides appear as soft issues. A manager can adjust approved rules or cross-train and allocate additional people, then repair the draft and confirm coverage.

### 6. Which steps are automated and which stay under human control?

Generation, revalidation, direct backup ranking, date repair previews and CSV export are automated. Operations staff decide who is qualified, approve leave and policy changes, accept or revise the resulting draft, and publish it. This keeps contractual commitments and employee decisions under accountable human control.

### 7. What would you change if the company doubled?

Benchmark solve time and memory with real demand patterns, use background jobs with progress and bounded retries, and paginate views. Split scheduling only where allocation networks and weekly capacity are independent. Normalize frequently queried records into indexed PostgreSQL tables as operational reporting and concurrent edits grow.

### 8. What would you improve with another week?

Add cross-month weekly capacity checks and versioned roster snapshots so changes can be traced and compared after publication. Then pilot the workflow with pod leads to refine conflict explanations and backup ranking using their feedback.

## Tests

From the root, run `python -m pytest -q backend` in the virtual environment. The tests cover seeded calendars, dedicated and shared coverage, capacity, backup eligibility, preview/persistence, publish gating, repair, CSV, and access control. Set `TEST_POSTGRES_URL` to a dedicated empty database to run the same end-to-end workflow on PostgreSQL.

For the Chrome walkthrough test, start the API against a **fresh test database** and start the web app. In `frontend`, run `npx playwright install chromium` then `npx playwright test`. To use installed Google Chrome, set `PLAYWRIGHT_CHANNEL=chrome` instead of downloading Chromium. The browser test writes to the test workspace.

## Deployment

- [Docker Compose](compose.yaml) runs both apps and PostgreSQL locally or on a Docker host. Set a strong `ADMIN_TOKEN` before exposing real data. Enter the token under **Workspace access**. With an empty token the workspace is editable by anyone with access.
- [Render Blueprint](render.yaml) provisions the Docker API, web app and PostgreSQL. It uses paid plans and requires a connected authorized repository and hosting account. Set `ADMIN_TOKEN` during creation.
- For a [Vercel frontend](frontend/vercel.json), use `frontend` as the project root, set `API_URL` to the HTTPS FastAPI origin, and give the backend a persistent PostgreSQL connection. The Next.js API proxy forwards requests from the browser to FastAPI and avoids cross-origin setup.
- Public deployment and a hosted repository require the submitter's authorized accounts. The submission also requires a recorded walkthrough and a verified LinkedIn URL.

See the [approach note](docs/APPROACH.md) and [demo script](docs/DEMO.md).
