from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Weekday = Literal[0, 1, 2, 3, 4, 5, 6]
Code = str


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")


class Named(Record):
    name: str = Field(min_length=1, max_length=100)


class Pod(Named):
    lead: str = ""


class Brand(Named):
    pod: Code


class Employee(Named):
    pod: Code
    fixed_off: list[Weekday] = []
    preferred_off: list[Weekday] = []
    max_days_per_week: int = Field(6, ge=1, le=7)
    works_holidays: bool = True


class Requirement(Record):
    brand: Code
    process: Code
    calendar: Literal["always", "no_holidays", "no_sundays_holidays"]
    minimum: int = Field(1, ge=1, le=50)
    day_minimum: dict[int, int] = {}
    block: Literal["AM", "PM", "Full"]
    load: int = Field(100, ge=1, le=100)

    @model_validator(mode="after")
    def validate_minimums(self):
        if any(not 0 <= day <= 6 or not 0 <= value <= 50 for day, value in self.day_minimum.items()):
            raise ValueError("Daily minimums require weekdays 0 through 6 and headcounts 0 through 50")
        return self


class Allocation(Record):
    employee: Code
    requirement: Code
    role: Literal["Primary", "Backup"]


class Holiday(Named):
    day: date


class Absence(Record):
    employee: Code
    start: date
    end: date
    kind: Literal["Planned leave", "Emergency leave", "Comp-off", "Unavailable"]

    @model_validator(mode="after")
    def validate_range(self):
        if self.start > self.end:
            raise ValueError("End date must be on or after start date")
        return self


class Configuration(BaseModel):
    pods: list[Pod]
    brands: list[Brand]
    employees: list[Employee]
    processes: list[Named]
    requirements: list[Requirement]
    allocations: list[Allocation]
    holidays: list[Holiday]
    absences: list[Absence]

    @model_validator(mode="after")
    def validate_references(self):
        ids = {}
        for name, rows in self:
            ids[name] = {row.id for row in rows}
            if len(ids[name]) != len(rows):
                raise ValueError(f"Duplicate identifier in {name}")
        employees = {row.id: row for row in self.employees}
        for pod in self.pods:
            if pod.lead and (pod.lead not in employees or employees[pod.lead].pod != pod.id):
                raise ValueError(f"Lead must belong to pod {pod.id}")
        for row in [*self.brands, *self.employees]:
            if row.pod not in ids["pods"]:
                raise ValueError(f"Unknown pod for {row.id}")
        for row in self.requirements:
            if row.brand not in ids["brands"] or row.process not in ids["processes"]:
                raise ValueError(f"Unknown brand or process for {row.id}")
        for row in self.allocations:
            if row.employee not in employees or row.requirement not in ids["requirements"]:
                raise ValueError(f"Unknown employee or requirement for {row.id}")
        for row in self.absences:
            if row.employee not in employees:
                raise ValueError(f"Unknown employee for {row.id}")
        for rows, keys in [
            (self.allocations, ("employee", "requirement")),
            (self.requirements, ("brand", "process")),
            (self.holidays, ("day",)),
        ]:
            if len({tuple(getattr(row, key) for key in keys) for row in rows}) != len(rows):
                raise ValueError(f"Duplicate combination of {', '.join(keys)}")
        return self


class Assignment(BaseModel):
    day: date
    requirement: Code
    employee: Code
