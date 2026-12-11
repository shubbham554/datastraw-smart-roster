import csv
import io
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import JSON, Column, Integer, MetaData, String, Table, create_engine, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from .domain import Absence, Assignment, Configuration
from .scheduler import Planning
from .seed import DEMO_MONTH, seed

metadata = MetaData()
workspace = Table("workspace", metadata, Column("id", Integer, primary_key=True),
                  Column("revision", Integer, nullable=False), Column("config", JSON, nullable=False))
rosters = Table("rosters", metadata, Column("month", String(7), primary_key=True),
                Column("schedule", JSON, nullable=False), Column("status", String(20), nullable=False),
                Column("solver", String(20), nullable=False))
events = Table("events", metadata, Column("revision", Integer, primary_key=True),
               Column("action", String(80), nullable=False), Column("details", JSON, nullable=False),
               Column("created", String(35), nullable=False))


class Operation(BaseModel):
    revision: int
    preview: bool = False


class ConfigChange(Operation):
    collection: Literal["pods", "brands", "employees", "processes", "requirements",
                        "allocations", "absences", "holidays"]
    record: dict | None = None
    remove_id: str | None = None


class Generate(Operation):
    start: date | None = None
    end: date | None = None


class Edit(Operation):
    day: date
    requirement: str
    employees: list[str] = Field(max_length=100)


class PracticeChange(BaseModel):
    revision: int
    day: date
    employee: str
    assignments: list[Assignment] = Field(max_length=10000)
    repair: bool = False


def create_app(url=None):
    url = url or os.getenv("DATABASE_URL", "sqlite:///./datastraw.db")
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    options = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False, "timeout": 30}
        if url == "sqlite://":
            options["poolclass"] = StaticPool
    engine = create_engine(url, **options)

    @asynccontextmanager
    async def lifespan(_app):
        metadata.create_all(engine)
        try:
            with engine.begin() as conn:
                if conn.execute(select(workspace.c.id)).scalar() is None:
                    conn.execute(insert(workspace).values(id=1, revision=0, config=seed().model_dump(mode="json")))
        except IntegrityError:
            with engine.connect() as conn:
                if conn.execute(select(workspace.c.id)).scalar() is None:
                    raise
        yield

    app = FastAPI(title="Datastraw Smart Roster", lifespan=lifespan)

    def authorize(x_admin_token: str = Header(default="")):
        expected = os.getenv("ADMIN_TOKEN")
        if expected and not secrets.compare_digest(x_admin_token.encode(), expected.encode()):
            raise HTTPException(401, "Enter the workspace admin token")

    def parse_month(month):
        try:
            value = date.fromisoformat(month + "-01")
            if value.isoformat()[:7] != month or not 1901 <= value.year <= 2099:
                raise ValueError
            return value
        except ValueError:
            raise HTTPException(422, "Use YYYY-MM, between 1901 and 2099") from None

    def snapshot(conn, month):
        query = select(workspace, rosters).select_from(
            workspace.outerjoin(rosters, rosters.c.month == month)
        ).where(workspace.c.id == 1)
        row = conn.execute(query).mappings().one()
        rows = [Assignment.model_validate(item) for item in (row.schedule or [])]
        return (row.revision, Configuration.model_validate(row.config), rows,
                row.status or "Unscheduled", row.solver or "")

    def record_change(conn, expected, action, details, **values):
        result = conn.execute(update(workspace).where(
            workspace.c.id == 1, workspace.c.revision == expected,
        ).values(revision=expected + 1, **values))
        if result.rowcount != 1:
            raise HTTPException(409, "Workspace changed. Reload and try again.")
        conn.execute(insert(events).values(revision=expected + 1, action=action, details=details,
                                          created=datetime.now(timezone.utc).isoformat()))
        return expected + 1

    def store_roster(conn, month, rows, status, solver):
        values = dict(schedule=[row.model_dump(mode="json") for row in rows], status=status, solver=solver)
        result = conn.execute(update(rosters).where(rosters.c.month == month).values(**values))
        if result.rowcount == 0:
            conn.execute(insert(rosters).values(month=month, **values))

    def payload(revision, config, plan, rows, status, solver):
        return dict(revision=revision, config=config, assignments=rows, status=status, solver=solver,
                    requires_admin=bool(os.getenv("ADMIN_TOKEN")),
                    days=plan.days, **plan.inspect(rows))

    @app.get("/health")
    def health():
        with engine.connect() as conn:
            conn.execute(select(workspace.c.id)).scalar_one()
        return {"status": "ok"}

    @app.get("/api/workspace")
    def get_workspace(month: str = DEMO_MONTH.isoformat()[:7]):
        month_date = parse_month(month)
        with engine.connect() as conn:
            revision, config, rows, status, solver = snapshot(conn, month)
        return payload(revision, config, Planning(config, month_date), rows, status, solver)

    @app.post("/api/config", dependencies=[Depends(authorize)])
    def change_config(change: ConfigChange, month: str = DEMO_MONTH.isoformat()[:7]):
        month_date = parse_month(month)
        with engine.begin() as conn:
            revision, config, rows, status, solver = snapshot(conn, month)
            if revision != change.revision:
                raise HTTPException(409, "Workspace changed. Reload and try again.")
            values = config.model_dump(mode="json")
            if (change.record is None) == (change.remove_id is None):
                raise HTTPException(422, "Supply exactly one record or removal ID")
            new_record = change.record
            rid = change.remove_id if new_record is None else new_record.get("id")
            records = values[change.collection]
            exists = any(row["id"] == rid for row in records)
            if new_record is None and not exists:
                raise HTTPException(404, "Record does not exist")
            values[change.collection] = [row for row in records if row["id"] != rid]
            if new_record is not None:
                if exists:
                    index = next(i for i, row in enumerate(records) if row["id"] == rid)
                    values[change.collection].insert(index, new_record)
                else:
                    values[change.collection].append(new_record)
            try:
                config = Configuration.model_validate(values)
            except ValidationError as error:
                raise HTTPException(422, error.errors(include_url=False, include_context=False,
                                                       include_input=False)) from None
            if status == "Published":
                status = "Draft"
            if not change.preview:
                revision = record_change(conn, revision, "Configuration changed",
                                         dict(collection=change.collection, id=rid),
                                         config=config.model_dump(mode="json"))
                conn.execute(update(rosters).where(rosters.c.status == "Published").values(status="Draft"))
        return payload(revision, config, Planning(config, month_date), rows, status, solver)

    @app.post("/api/roster/{month}/generate")
    def generate(month: str, operation: Generate, x_admin_token: str = Header(default="")):
        if not operation.preview or operation.start or operation.end:
            authorize(x_admin_token)
        month_date = parse_month(month)
        with engine.connect() as conn:
            revision, config, previous, _, _ = snapshot(conn, month)
        if revision != operation.revision:
            raise HTTPException(409, "Workspace changed. Reload and try again.")
        plan = Planning(config, month_date)
        if bool(operation.start) != bool(operation.end):
            raise HTTPException(422, "Provide both repair dates")
        targets = None
        if operation.start and operation.end:
            if operation.start not in plan.days or operation.end not in plan.days or operation.start > operation.end:
                raise HTTPException(422, "Select an ordered date range inside this month")
            targets = [day for day in plan.days if operation.start <= day <= operation.end]
        try:
            rows, solver = plan.solve(previous if targets else (), targets)
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from None
        if not operation.preview:
            with engine.begin() as conn:
                revision = record_change(conn, revision, "Roster repaired" if targets else "Roster generated",
                                         dict(month=month, days=len(targets or plan.days)))
                store_roster(conn, month, rows, "Draft", solver)
        return payload(revision, config, plan, rows, "Draft", solver)

    @app.post("/api/roster/{month}/practice")
    def practice(month: str, change: PracticeChange):
        month_date = parse_month(month)
        with engine.connect() as conn:
            revision, config, _, _, _ = snapshot(conn, month)
        if revision != change.revision:
            raise HTTPException(409, "Workspace changed. Reload and try again.")
        plan = Planning(config, month_date)
        days = set(plan.days)
        if change.day not in days or change.employee not in plan.employees:
            raise HTTPException(422, "Choose an employee and a date in this practice roster")
        rows = change.assignments
        if any(row.day not in days or row.employee not in plan.employees or
               row.requirement not in plan.requirements for row in rows):
            raise HTTPException(422, "Practice assignments must belong to this workspace and month")
        config.absences.append(Absence(id="practice-emergency-leave", employee=change.employee,
                                       start=change.day, end=change.day, kind="Emergency leave"))
        plan = Planning(config, month_date)
        solver = ""
        if change.repair:
            try:
                rows, solver = plan.solve(rows, [change.day])
            except RuntimeError as error:
                raise HTTPException(503, str(error)) from None
        return payload(revision, config, plan, rows, "Practice", solver)

    @app.post("/api/roster/{month}/edit", dependencies=[Depends(authorize)])
    def edit(month: str, operation: Edit):
        month_date = parse_month(month)
        with engine.begin() as conn:
            revision, config, rows, _, solver = snapshot(conn, month)
            if revision != operation.revision:
                raise HTTPException(409, "Workspace changed. Reload and try again.")
            plan = Planning(config, month_date)
            if operation.day not in plan.days or operation.requirement not in plan.requirements:
                raise HTTPException(422, "Choose a date and process in this roster")
            retained = [row for row in rows if (row.day, row.requirement) != (operation.day, operation.requirement)]
            replacement = [Assignment(day=operation.day, requirement=operation.requirement, employee=eid)
                           for eid in operation.employees]
            rows = retained + replacement
            before = {tuple(sorted(item.items())) for item in plan.inspect(retained)["issues"]
                      if item["kind"] == "invalid"}
            validation = plan.inspect(rows)
            invalid = [item for item in validation["issues"] if item["kind"] == "invalid" and
                       (tuple(sorted(item.items())) not in before or
                        (item["day"], item["requirement"]) == (operation.day, operation.requirement))]
            if not operation.preview:
                if invalid:
                    raise HTTPException(422, invalid[0]["message"])
                revision = record_change(conn, revision, "Assignment edited",
                                         dict(month=month, day=str(operation.day), requirement=operation.requirement))
                store_roster(conn, month, rows, "Draft", solver)
        return payload(revision, config, plan, rows, "Draft", solver) | {"edit_errors": invalid}

    @app.get("/api/roster/{month}/backups", dependencies=[Depends(authorize)])
    def backups(month: str, day: date, requirement: str):
        month_date = parse_month(month)
        with engine.connect() as conn:
            revision, config, rows, _, _ = snapshot(conn, month)
        plan = Planning(config, month_date)
        if day not in plan.days or requirement not in plan.requirements:
            raise HTTPException(422, "Choose a date and process in this roster")
        return {"candidates": plan.backups(day, requirement, rows), "revision": revision}

    @app.post("/api/roster/{month}/publish", dependencies=[Depends(authorize)])
    def publish(month: str, operation: Operation):
        month_date = parse_month(month)
        with engine.begin() as conn:
            revision, config, rows, status, solver = snapshot(conn, month)
            if revision != operation.revision:
                raise HTTPException(409, "Workspace changed. Reload and try again.")
            plan = Planning(config, month_date)
            if status == "Unscheduled" or any(x["kind"] != "preference" for x in plan.inspect(rows)["issues"]):
                raise HTTPException(409, "Resolve all coverage gaps and hard conflicts before publishing")
            if not operation.preview and status != "Published":
                revision = record_change(conn, revision, "Roster published", dict(month=month))
                store_roster(conn, month, rows, "Published", solver)
        return payload(revision, config, plan, rows, "Published", solver)

    @app.get("/api/activity", dependencies=[Depends(authorize)])
    def activity():
        with engine.connect() as conn:
            return [dict(row) for row in conn.execute(
                select(events).order_by(events.c.revision.desc()).limit(50)).mappings()]

    @app.get("/api/roster/{month}/export", dependencies=[Depends(authorize)])
    def export(month: str):
        month_date = parse_month(month)
        with engine.connect() as conn:
            _, config, rows, _, _ = snapshot(conn, month)
        data = Planning(config, month_date).inspect(rows)
        brands = {row.id: row.name for row in config.brands}
        people = {row.id: row.name for row in config.employees}
        processes = {row.id: row.name for row in config.processes}
        requirements = {row.id: row for row in config.requirements}

        def safe(value):
            return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Date", "Brand", "Process", "Minimum", "Covered", "Eligible staff"])
        for cell in data["cells"]:
            req = requirements[cell["requirement"]]
            names = ", ".join(people[employee] for employee in cell["employees"])
            writer.writerow([cell["day"], safe(brands[req.brand]), safe(processes[req.process]),
                             cell["minimum"], len(cell["employees"]), safe(names)])
        return Response(output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="datastraw-{month}.csv"'})

    return app


app = create_app()
