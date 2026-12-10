from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, timedelta

from ortools.sat.python import cp_model

from .domain import Assignment, Configuration

BLOCKS = {"AM": ("AM",), "PM": ("PM",), "Full": ("AM", "PM")}


def week(day):
    return day - timedelta(days=day.weekday())


class Planning:
    def __init__(self, config: Configuration, month: date):
        self.days = [month.replace(day=i + 1) for i in range(monthrange(month.year, month.month)[1])]
        self.employees = {row.id: row for row in config.employees}
        self.requirements = {row.id: row for row in config.requirements}
        self.roles = defaultdict(dict)
        for row in config.allocations:
            self.roles[row.requirement][row.employee] = row.role
        self.holidays = {row.day: row.name for row in config.holidays}
        self.absences = defaultdict(list)
        for row in config.absences:
            self.absences[row.employee].append(row)

    def demand(self, day, req):
        if req.calendar != "always" and day in self.holidays:
            return 0
        if req.calendar == "no_sundays_holidays" and day.weekday() == 6:
            return 0
        return req.day_minimum.get(day.weekday(), req.minimum)

    def availability(self, day, employee):
        for absence in self.absences[employee.id]:
            if absence.start <= day <= absence.end:
                return absence.kind
        if day.weekday() in employee.fixed_off:
            return "Weekly off"
        if day in self.holidays and not employee.works_holidays:
            return "Public holiday"
        return None

    def ineligible(self, row):
        req = self.requirements.get(row.requirement)
        employee = self.employees.get(row.employee)
        if not employee or not req or row.employee not in self.roles[row.requirement]:
            return "Employee has no current allocation to this process"
        if not self.demand(row.day, req):
            return "Process is closed on this date"
        return self.availability(row.day, employee)

    def inspect(self, rows):
        legal = []
        issues = []
        for row in rows:
            reason = self.ineligible(row)
            if reason:
                issues.append(self.issue(row, "invalid", reason))
            else:
                legal.append(row)
        loads, worked, seen = Counter(), defaultdict(set), Counter()
        for row in legal:
            req = self.requirements[row.requirement]
            worked[row.employee, week(row.day)].add(row.day)
            seen[row.day, row.requirement, row.employee] += 1
            for block in BLOCKS[req.block]:
                loads[row.day, row.employee, block] += req.load

        coverage = defaultdict(list)
        for row in legal:
            req = self.requirements[row.requirement]
            employee = self.employees[row.employee]
            reason = None
            if seen[row.day, row.requirement, row.employee] > 1:
                reason = "Duplicate assignment"
            elif any(loads[row.day, row.employee, block] > 100 for block in BLOCKS[req.block]):
                reason = "Overlapping responsibilities exceed shift capacity"
            elif len(worked[row.employee, week(row.day)]) > employee.max_days_per_week:
                reason = "Maximum working days exceeded"
            if reason:
                issues.append(self.issue(row, "invalid", reason))
                continue
            coverage[row.day, row.requirement].append(row.employee)
            if row.day.weekday() in employee.preferred_off:
                issues.append(self.issue(row, "preference", "Preferred off day used for coverage"))

        cells = []
        for day in self.days:
            for req in self.requirements.values():
                minimum = self.demand(day, req)
                people = coverage[day, req.id]
                cells.append(dict(day=day, requirement=req.id, minimum=minimum, employees=people))
                if len(people) < minimum:
                    issues.append(dict(day=day, requirement=req.id, kind="gap",
                                       message=f"Needs {minimum}; {len(people)} eligible employees scheduled"))
        statuses = []
        for employee in self.employees.values():
            for day in self.days:
                status = self.availability(day, employee)
                if not status:
                    status = "Working" if day in worked[employee.id, week(day)] else "Unscheduled"
                statuses.append(dict(day=day, employee=employee.id, status=status))
        return dict(cells=cells, issues=issues, statuses=statuses)

    @staticmethod
    def issue(row, kind, message):
        return {**row.model_dump(), "kind": kind, "message": message}

    def backups(self, day, requirement, rows):
        req = self.requirements[requirement]
        results = []
        occupied = {row.employee for row in rows if row.day == day and row.requirement == requirement}
        for employee, role in self.roles[requirement].items():
            candidate = Assignment(day=day, requirement=requirement, employee=employee)
            if employee in occupied or self.ineligible(candidate):
                continue
            staff_rows = [row for row in rows if row.employee == employee and not self.ineligible(row)]
            dates = {row.day for row in staff_rows if week(row.day) == week(day)}
            if len(dates | {day}) > self.employees[employee].max_days_per_week:
                continue
            loads = Counter()
            for row in staff_rows:
                if row.day == day:
                    other = self.requirements[row.requirement]
                    for block in BLOCKS[other.block]:
                        loads[block] += other.load
            if any(loads[block] + req.load > 100 for block in BLOCKS[req.block]):
                continue
            preferred = day.weekday() in self.employees[employee].preferred_off
            results.append(dict(employee=employee, role=role, preferred_off=preferred,
                                working_days=len(dates), busiest_block=max(loads[block] for block in BLOCKS[req.block])))
        return sorted(results, key=lambda row: (row["preferred_off"], row["role"] != "Primary",
                                                row["busiest_block"], row["working_days"], row["employee"]))

    def solve(self, previous=(), targets=None):
        targets = set(self.days if targets is None else targets)
        retained = [row for row in previous if row.day not in targets]
        old = {(row.day, row.requirement, row.employee) for row in previous if row.day in targets}
        model = cp_model.CpModel()
        options = []
        capacity = defaultdict(list)
        on_day = defaultdict(list)
        frozen_days = defaultdict(set)
        frozen_load = Counter()
        for row in retained:
            if self.ineligible(row):
                continue
            frozen_days[row.employee, week(row.day)].add(row.day)
            req = self.requirements[row.requirement]
            for block in BLOCKS[req.block]:
                frozen_load[row.day, row.employee, block] += req.load

        penalties, gaps = [], []
        for day in sorted(targets):
            for req in self.requirements.values():
                minimum = self.demand(day, req)
                if not minimum:
                    continue
                team = []
                for eid, role in self.roles[req.id].items():
                    employee = self.employees[eid]
                    if self.availability(day, employee):
                        continue
                    var = model.new_bool_var(f"{day}:{req.id}:{eid}")
                    team.append(var)
                    key = day, req.id, eid
                    options.append((key, var))
                    on_day[day, eid].append(var)
                    for block in BLOCKS[req.block]:
                        capacity[day, eid, block].append(var * req.load)
                    cost = 1 + 3 * (role == "Backup") + 12 * (day.weekday() in employee.preferred_off)
                    if old:
                        cost += -25 if key in old else 25
                    penalties.append((var, cost))
                missing = model.new_int_var(0, minimum, f"missing:{day}:{req.id}")
                model.add(sum(team) + missing == minimum)
                gaps.append(missing)

        for key, terms in capacity.items():
            model.add(sum(terms) <= max(0, 100 - frozen_load[key]))
        work_week = defaultdict(list)
        for (day, employee), terms in on_day.items():
            working = model.new_bool_var(f"working:{day}:{employee}")
            model.add_max_equality(working, terms)
            work_week[employee, week(day)].append(working)
        for (employee, monday), flags in work_week.items():
            remaining = self.employees[employee].max_days_per_week - len(frozen_days[employee, monday])
            model.add(sum(flags) <= max(0, remaining))

        priority = 1 + sum(abs(cost) for _, cost in penalties)
        model.minimize(priority * sum(gaps) + sum(var * cost for var, cost in penalties))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 8
        solver.parameters.num_workers = 4
        status = solver.solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            raise RuntimeError(f"Solver status {solver.status_name(status)}")
        generated = [
            Assignment(day=day, requirement=req, employee=eid)
            for (day, req, eid), var in options if solver.value(var)
        ]
        return sorted([*retained, *generated], key=lambda row: (row.day, row.requirement, row.employee)), solver.status_name(status)
