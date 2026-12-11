import os
from collections import Counter
from datetime import date

import pytest
from fastapi.testclient import TestClient

from .api import create_app
from .domain import Assignment
from .scheduler import Planning
from .seed import DEMO_MONTH, seed

DAY = date(2027, 1, 5)


def staff(day, requirement, employee):
    return Assignment(day=day, requirement=requirement, employee=employee)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path / 'roster.db'}")) as api:
        yield api


def test_seed_calendars_and_allocations():
    config = seed()
    assert len(config.employees) == 35
    assert len(config.brands) == 25
    assert len(config.pods) == 5
    primaries = {brand.id: set() for brand in config.brands}
    requirements = {row.id: row for row in config.requirements}
    for allocation in config.allocations:
        if allocation.role == "Primary":
            primaries[requirements[allocation.requirement].brand].add(allocation.employee)
    assert Counter(map(len, primaries.values())) == {1: 20, 2: 3, 3: 2}
    plan = Planning(config, DEMO_MONTH)
    sunday, holiday = date(2027, 1, 3), date(2027, 1, 26)
    assert plan.demand(sunday, plan.requirements["b0-cs"]) == 1
    assert plan.demand(holiday, plan.requirements["b0-cs"]) == 1
    assert plan.demand(sunday, plan.requirements["b1-cs"]) == 1
    assert not plan.demand(holiday, plan.requirements["b1-cs"])
    assert not plan.demand(sunday, plan.requirements["b0-acc"])


def test_overlap_cannot_inflate_coverage_and_split_shifts_are_legal():
    plan = Planning(seed(), DEMO_MONTH)
    legal = [staff(DAY, "b0-cs", "e0"), staff(DAY, "b0-acc", "e0")]
    assert not any(issue["kind"] == "invalid" for issue in plan.inspect(legal)["issues"])
    overlapping = [staff(DAY, "b0-cs", "e6"), staff(DAY, "b1-cs", "e6")]
    result = plan.inspect(overlapping)
    assert sum(issue["kind"] == "invalid" for issue in result["issues"]) == 2
    cell = next(cell for cell in result["cells"] if cell["day"] == DAY and cell["requirement"] == "b0-cs")
    assert cell["employees"] == []


def test_impossible_day_is_reported_and_qualification_is_required():
    config = seed()
    config.allocations = [
        row for row in config.allocations if row.requirement != "b0-cs" or row.employee == "e0"
    ]
    plan = Planning(config, DEMO_MONTH)
    monday = date(2027, 1, 4)
    rows, status = plan.solve(targets=[monday])
    assert status in {"OPTIMAL", "FEASIBLE"}
    assert any(row["kind"] == "gap" and row["day"] == monday and row["requirement"] == "b0-cs"
               for row in plan.inspect(rows)["issues"])
    assert plan.backups(monday, "b0-cs", rows) == []


def test_shared_process_counts_available_headcount():
    config = seed()
    plan = Planning(config, DEMO_MONTH)
    req = plan.requirements["b20-cs"]
    req.day_minimum[DAY.weekday()] = 3
    assert plan.demand(DAY, req) == 3
    req.day_minimum.clear()
    rows = [staff(DAY, "b20-cs", "e4"), staff(DAY, "b20-cs", "e5")]
    result = plan.inspect(rows)
    cell = next(item for item in result["cells"] if item["day"] == DAY and item["requirement"] == req.id)
    assert len(cell["employees"]) == 2
    cell = next(item for item in plan.inspect(rows[:1])["cells"] if item["day"] == DAY and item["requirement"] == req.id)
    assert len(cell["employees"]) == 1
    assert {"e5", "e6"}.issubset({row["employee"] for row in plan.backups(DAY, req.id, rows[:1])})


def test_weekly_maximum_can_disqualify_direct_backup():
    config = seed()
    employee = next(row for row in config.employees if row.id == "e6")
    employee.max_days_per_week = 1
    plan = Planning(config, DEMO_MONTH)
    rows = [staff(date(2027, 1, 6), "b0-cs", "e6")]
    assert "e6" not in {row["employee"] for row in plan.backups(DAY, "b0-cs", rows)}


def exercise_workflow(api):
    assert api.get("/health").json() == {"status": "ok"}
    base = "/api/roster/2027-01"
    def call(path, revision, **values):
        return api.post(path, json={"revision": revision, **values})

    initial = api.get("/api/workspace").json()
    generated = call(base + "/generate", initial["revision"])
    assert generated.is_success, generated.text[:300]
    roster = generated.json()
    assert all(row["kind"] == "preference" for row in roster["issues"])
    assert len(roster["assignments"]) > 1000
    rows = roster["assignments"]
    day = DAY.isoformat()
    assert {"day": day, "employee": "e0", "requirement": "b0-cs"} in rows
    published = call(base + "/publish", roster["revision"]).json()
    assert published["status"] == "Published"
    assert call(base + "/publish", roster["revision"]).status_code == 409
    change = dict(collection="absences", record=dict(
        id="test-emergency", employee="e0", start=day, end=day, kind="Emergency leave"))
    dry_run = call("/api/config", published["revision"], preview=True, **change).json()
    assert dry_run["revision"] == published["revision"]
    assert api.get("/api/workspace").json()["status"] == "Published"
    assert any(row["kind"] == "gap" and row["requirement"] == "b0-cs" and row["day"] == day
               for row in dry_run["issues"])
    saved = call("/api/config", published["revision"], **change).json()
    assert saved["status"] == "Draft"
    assert call(base + "/publish", saved["revision"]).status_code == 409
    recommendations = api.get(base + "/backups", params=dict(day=day, requirement="b0-cs")).json()
    assert "e0" not in {row["employee"] for row in recommendations["candidates"]}
    bad = dict(day=day, requirement="b0-cs", employees=["e0"])
    preview = call(base + "/edit", saved["revision"], preview=True, **bad).json()
    assert preview["edit_errors"][0]["message"] == "Emergency leave"
    assert call(base + "/edit", saved["revision"], **bad).status_code == 422
    assert api.get("/api/workspace").json()["revision"] == saved["revision"]
    repaired = call(base + "/generate", saved["revision"], start=day, end=day).json()
    assert [row for row in rows if row["day"] != day] == [
        row for row in repaired["assignments"] if row["day"] != day]
    assert all(row["kind"] == "preference" for row in repaired["issues"])
    backups = [row["employee"] for row in repaired["assignments"] if row["day"] == day and row["requirement"] == "b0-cs"]
    assert backups and "e0" not in backups
    valid = dict(day=day, requirement="b0-cs", employees=[])
    saved_edit = call(base + "/edit", repaired["revision"], **valid).json()
    assert any(row["kind"] == "gap" and row["requirement"] == "b0-cs" and row["day"] == day
               for row in saved_edit["issues"])
    assert call(base + "/edit", saved_edit["revision"], **(valid | {"employees": backups})).is_success
    assert "Date,Brand,Process" in api.get(base + "/export").text
    assert api.get("/api/activity").json()[0]["action"] == "Assignment edited"


def test_end_to_end_sqlite(client):
    exercise_workflow(client)


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="Set TEST_POSTGRES_URL to an empty test database")
def test_end_to_end_postgres(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    with TestClient(create_app(os.environ["TEST_POSTGRES_URL"])) as api:
        exercise_workflow(api)


def test_public_workspace_keeps_roster_changes_protected(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    workspace = client.get("/api/workspace")
    assert workspace.status_code == 200
    assert workspace.json()["requires_admin"] is True
    operation = {"revision": workspace.json()["revision"], "preview": True}
    generate = "/api/roster/2027-01/generate"
    assert client.post(generate, json=operation | {"preview": False}).status_code == 401
    assert client.post(generate, json=operation | {"start": "2027-01-05", "end": "2027-01-05"}).status_code == 401
    sample = client.post(generate, json=operation)
    assert sample.status_code == 200
    assert sample.json()["assignments"]
    practice = "/api/roster/2027-01/practice"
    assignments = sample.json()["assignments"]
    scenario = dict(revision=workspace.json()["revision"], employee="e0",
                    day=DAY.isoformat(), assignments=assignments)
    on_leave = client.post(practice, json=scenario)
    assert on_leave.status_code == 200
    assert any(issue["kind"] == "gap" and issue["day"] == scenario["day"]
               for issue in on_leave.json()["issues"])
    repaired = client.post(practice, json=scenario | {"repair": True})
    assert repaired.status_code == 200
    assert all(issue["kind"] == "preference" for issue in repaired.json()["issues"])
    assert [row for row in repaired.json()["assignments"] if row["day"] != scenario["day"]] == [
        row for row in assignments if row["day"] != scenario["day"]
    ]
    assert client.get("/api/workspace").json() == workspace.json()
    path = "/api/roster/2027-01/publish"
    assert client.post(path, json=operation).status_code == 401
    assert client.post(path, json=operation, headers={"X-Admin-Token": "test-token"}).status_code == 409


def test_weekday_override_round_trips_through_json(client):
    original = client.get("/api/workspace").json()
    rule = next(row for row in original["config"]["requirements"] if row["id"] == "b0-cs")
    rule["day_minimum"] = {"1": 2}
    result = client.post("/api/config", json=dict(revision=original["revision"],
                                                 collection="requirements", record=rule))
    assert result.status_code == 200, result.text[:300]
    reloaded = client.get("/api/workspace").json()
    assert any(cell["day"] == DAY.isoformat() and cell["requirement"] == "b0-cs" and cell["minimum"] == 2
               for cell in reloaded["cells"])

