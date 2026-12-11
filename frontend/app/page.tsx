"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, ArrowDownToLine, BriefcaseBusiness, CalendarDays, Check, ChevronLeft, ChevronRight, CircleHelp, Grid2X2, Layers, RotateCw, Settings2, Sparkles, Users, X } from "lucide-react";
import ConfigurationPanel from "./configuration";
import { byId, Candidate, dates, Issue, label, person, requirementName, Workspace } from "./types";

const views = [["company", "Company", Grid2X2], ["pod", "Pod", Users], ["brand", "Brand", BriefcaseBusiness],
  ["process", "Process", Layers], ["employee", "Employee", CalendarDays]] as const;
type View = typeof views[number][0];
type EditSelection = { day: string; requirement: string };
type Event = { revision: number; action: string; created: string; details: Record<string, unknown> };

async function request<T>(path: string, token: string, body?: Record<string, unknown>): Promise<T> {
  const response = await fetch(path, { cache: "no-store", headers: { "Content-Type": "application/json", "X-Admin-Token": token }, ...(body ? { method: "POST", body: JSON.stringify(body) } : {}) });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map(entry => entry.msg).join(" · ") : `Request failed (${response.status})`);
  }
  return response.json();
}

export default function Home() {
  const [token, setToken] = useState("");
  const [month, setMonth] = useState("2027-01");
  const [data, setData] = useState<Workspace>();
  const [view, setView] = useState<View>("company");
  const [filter, setFilter] = useState("");
  const [screen, setScreen] = useState("roster");
  const [events, setEvents] = useState<Event[]>([]);
  const [busy, setBusy] = useState(false);
  const [fault, setFault] = useState("");
  const [notice, setNotice] = useState("");
  const [edit, setEdit] = useState<EditSelection>();
  const [staff, setStaff] = useState<string[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [preview, setPreview] = useState<Workspace>();
  const [repair, setRepair] = useState<{ start: string; end: string }>();
  const [dayFocus, setDayFocus] = useState("");
  const [showIssues, setShowIssues] = useState(false);
  const [access, setAccess] = useState(false);
  const [practice, setPractice] = useState<{ employee: string; day: string; stage: "ready" | "leave" | "repaired" }>();
  const operation = `/api/roster/${month}`;

  useEffect(() => setToken(sessionStorage.getItem("datastraw-admin") ?? ""), []);
  useEffect(() => {
    let current = true;
    request<Workspace>(`/api/workspace?month=${month}`, token)
      .then(result => { if (current) { setData(result); setFault(""); } })
      .catch(error => { if (current) setFault(error.message); });
    return () => { current = false; };
  }, [month, token]);
  useEffect(() => {
    if (screen !== "activity") return;
    request<Event[]>("/api/activity", token).then(setEvents).catch(error => setFault(error.message));
  }, [screen, token, data?.revision]);

  const run = useCallback(async (path: string, body: Record<string, unknown>, message = "") => {
    if (!data) return;
    setBusy(true);
    setFault("");
    setNotice("");
    try {
      const result = await request<Workspace>(path, token, { revision: data.revision, ...body });
      if (!body.preview) {
        setData(result);
        setNotice(message);
      }
      return result;
    } catch (error) {
      setFault((error as Error).message);
    } finally {
      setBusy(false);
    }
  }, [data, token]);

  const index = useMemo(() => {
    const cellMap = new Map(data?.cells.map(cell => [`${cell.requirement}:${cell.day}`, cell]));
    const statusMap = new Map(data?.statuses.map(row => [`${row.employee}:${row.day}`, row.status]));
    const assignments = new Map<string, string[]>();
    for (const row of data?.assignments ?? []) {
      const key = `${row.employee}:${row.day}`;
      const group = assignments.get(key) ?? [];
      group.push(row.requirement);
      assignments.set(key, group);
    }
    return { cellMap, statusMap, assignments };
  }, [data]);

  function chooseMonth(value: string) {
    if (busy) return;
    if (!/^\d{4}-\d{2}$/.test(value) || value === month) return;
    setData(undefined);
    setMonth(value);
    setDayFocus("");
    setFault("");
    setNotice("");
  }
  async function changePractice(repairDay: boolean) {
    if (!data || !practice) return;
    const result = await run(`${operation}/practice`, {
      preview: true, employee: practice.employee, day: practice.day,
      assignments: data.assignments, repair: repairDay,
    });
    if (result) {
      setData(result);
      setPractice({ ...practice, stage: repairDay ? "repaired" : "leave" });
      setShowIssues(!repairDay);
      setNotice(repairDay ? "Practice date repaired." : "Emergency leave added to this practice roster.");
    }
  }
  function moveMonth(by: number) {
    const [year, number] = month.split("-").map(Number);
    const shifted = new Date(Date.UTC(year, number - 1 + by, 1)).toISOString().slice(0, 7);
    chooseMonth(shifted);
  }
  async function openEdit(selection: EditSelection) {
    setEdit(selection);
    setStaff(data?.assignments.filter(row => row.day === selection.day && row.requirement === selection.requirement).map(row => row.employee) ?? []);
    setCandidates([]);
    setPreview(undefined);
    try {
      const result = await request<{ candidates: Candidate[] }>(`${operation}/backups?day=${selection.day}&requirement=${encodeURIComponent(selection.requirement)}`, token);
      setCandidates(result.candidates);
    } catch (error) { setFault((error as Error).message); }
  }
  function toggleStaff(id: string) {
    setStaff(current => current.includes(id) ? current.filter(employee => employee !== id) : [...current, id]);
    setPreview(undefined);
  }
  async function download() {
    try {
      const response = await fetch(`${operation}/export`, { headers: { "X-Admin-Token": token } });
      if (!response.ok) throw new Error("Export failed");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `datastraw-${month}.csv`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) { setFault((error as Error).message); }
  }

  const config = data?.config;
  const coverage = data?.cells.filter(cell => cell.minimum > 0) ?? [];
  const covered = coverage.filter(cell => cell.employees.length >= cell.minimum);
  const fill = coverage.length ? Math.round(covered.length * 100 / coverage.length) : 0;
  const gaps = data?.issues.filter(issue => issue.kind === "gap") ?? [];
  const conflicts = data?.issues.filter(issue => issue.kind === "invalid") ?? [];
  const preferences = data?.issues.filter(issue => issue.kind === "preference") ?? [];
  const personView = view !== "brand" && view !== "process";
  const pick = view === "pod" ? config?.pods : view === "brand" ? config?.brands : view === "process" ? config?.processes : view === "employee" ? config?.employees : undefined;
  const rows = personView ? config?.employees.filter(row => !filter || (view === "pod" ? row.pod === filter : row.id === filter))
    : config?.requirements.filter(row => !filter || (view === "brand" ? row.brand === filter : row.process === filter));
  const days = dayFocus ? [dayFocus] : data?.days ?? [];
  const selectedPod = view === "pod" ? byId(config?.pods ?? [], filter) : undefined;
  const issueButton = (issue: Issue, key: number) => <button className="issue" key={key} onClick={() => {
    if (byId(config?.requirements ?? [], issue.requirement)) void openEdit(issue);
  }}><span className={`state ${issue.kind}`}>{issue.kind === "gap" ? "Coverage gap" : issue.kind === "invalid" ? "Conflict" : "Preference"}</span>
    <strong>{config && requirementName(config, issue.requirement)}</strong><span>{dates(issue.day, { month: "short", day: "numeric" })} · {issue.employee && config ? `${person(config, issue.employee)} · ` : ""}{issue.message}</span></button>;

  return <div className="shell">
    <aside className="sidebar">
      <div className="logo"><span className="logo-mark"><Layers size={20}/></span><div><strong>Datastraw</strong><small>Workforce operations</small></div></div>
      <div className="nav-group">
        <button className={screen === "roster" ? "active" : ""} onClick={() => setScreen("roster")}><CalendarDays size={18}/> Roster planner</button>
        <button className={screen === "settings" ? "active" : ""} onClick={() => setScreen("settings")}><Settings2 size={18}/> Configuration</button>
        <button className={screen === "activity" ? "active" : ""} onClick={() => setScreen("activity")}><Activity size={18}/> Activity log</button>
      </div>
      <button className="access" onClick={() => setAccess(true)}><CircleHelp size={17}/> Workspace access</button>
    </aside>
    <main>
      <header className="topbar"><span>Operations <ChevronRight size={13}/> <strong>{screen === "roster" ? "Roster planner" : screen === "settings" ? "Configuration" : "Activity log"}</strong></span>
        <div className="top-actions"><span className="avatar">OP</span></div></header>
      <div className="content">
        <div className="title-row"><div><h1>{screen === "roster" ? "Roster planner" : screen === "settings" ? "Configuration" : "Activity log"}</h1>
          <p>{screen === "roster" ? "Plan shifts and track daily coverage across every brand." : screen === "settings" ? "Configure the rules that shape your roster." : "Review recent changes to rosters and configuration."}</p></div>
          {screen === "roster" && <div className="actions"><button onClick={() => void download()} disabled={!data}><ArrowDownToLine size={16}/> Export CSV</button>
            <button className="primary" disabled={busy || !data} onClick={async () => {
              if (data?.requires_admin && !token) {
                const result = await run(`${operation}/generate`, { preview: true });
                if (result) {
                  setData({ ...result, status: "Practice" });
                  setPractice({ employee: result.config.employees[0]?.id ?? "", day: result.days[4] ?? result.days[0], stage: "ready" });
                  setNotice("Practice roster generated. The shared roster was not changed.");
                }
              } else {
                await run(`${operation}/generate`, {}, "Monthly roster generated.");
              }
            }}><Sparkles size={16}/> {busy ? "Working…" : "Generate roster"}</button></div>}</div>
        {fault && !edit && !repair && <div role="alert" className="notice error">{fault} {fault.includes("admin token") && <button onClick={() => setAccess(true)}>Enter token</button>}<button className="icon" aria-label="Dismiss error" onClick={() => setFault("")}><X size={16}/></button></div>}
        {notice && <div role="status" className="notice success"><Check size={16}/> {notice}<button className="icon" aria-label="Dismiss message" onClick={() => setNotice("")}><X size={16}/></button></div>}
        {!data && !fault && <p className="notice">Loading workspace…</p>}
        {data && config && screen === "roster" && <>
          {data.status === "Practice" && practice && <section className="panel notice" aria-label="Practice leave and repair">
            <strong>Practice leave and repair</strong>
            <label>Employee <select aria-label="Practice employee" value={practice.employee} disabled={busy || practice.stage !== "ready"}
              onChange={e => setPractice({ ...practice, employee: e.target.value })}>
              {config.employees.map(employee => <option key={employee.id} value={employee.id}>{label(employee)}</option>)}
            </select></label>
            <label>Date <input type="date" aria-label="Practice leave date" value={practice.day} min={data.days[0]} max={data.days.at(-1)}
              disabled={busy || practice.stage !== "ready"} onChange={e => setPractice({ ...practice, day: e.target.value })}/></label>
            <button disabled={busy || practice.stage !== "ready" || !data.days.includes(practice.day) || !practice.employee}
              onClick={() => void changePractice(false)}>Add emergency leave</button>
            <button className="primary" disabled={busy || practice.stage !== "leave"} onClick={() => void changePractice(true)}>Repair practice date</button>
          </section>}
          <div className="metrics">
            <div><span><Users size={16}/> Employees</span><strong>{config.employees.length}</strong><small>Across {config.pods.length} operational pods</small></div>
            <div><span><BriefcaseBusiness size={16}/> Brands</span><strong>{config.brands.length}</strong><small>{config.requirements.length} process coverage rules</small></div>
            <div><span><Check size={16}/> Coverage</span><strong>{data.status === "Unscheduled" ? "—" : `${fill}%`}</strong><small>{covered.length} of {coverage.length} required process-days</small></div>
            <div><span><AlertTriangle size={16}/> Open issues</span><strong>{data.status === "Unscheduled" ? "—" : gaps.length + conflicts.length}</strong><small>{data.status === "Unscheduled" ? "Generate a roster to review" : `${gaps.length} gaps · ${conflicts.length} conflicts`}</small></div>
          </div>
          <section className="panel">
            <div className="panel-head">
              <div><div className="heading-line"><h2>{dates(`${month}-01`, { month: "long", year: "numeric" })}</h2><span className={`state ${data.status.toLowerCase()}`}>{data.status}</span></div>
                <p>{selectedPod?.lead ? `Pod lead · ${person(config, String(selectedPod.lead))}` : "Monthly schedule and process coverage"}</p></div>
              <div className="actions"><div className="month-control"><button aria-label="Previous month" onClick={() => moveMonth(-1)}><ChevronLeft size={16}/></button><input aria-label="Roster month" type="month" value={month} min="1901-01" max="2099-12" onChange={e => chooseMonth(e.target.value)} /><button aria-label="Next month" onClick={() => moveMonth(1)}><ChevronRight size={16}/></button></div>
                <button disabled={busy || data.status === "Unscheduled" || data.status === "Practice"} onClick={() => { setRepair({ start: dayFocus || `${month}-01`, end: dayFocus || `${month}-01` }); setPreview(undefined); setFault(""); }}><RotateCw size={15}/> Repair dates</button>
                <button disabled={busy || data.status !== "Draft" || gaps.length + conflicts.length > 0} onClick={() => void run(`${operation}/publish`, {}, "Roster published.")}>Publish</button></div>
            </div>
            <div className="tabs" aria-label="Roster views">{views.map(([id, title, Icon]) => <button className={view === id ? "selected" : ""} key={id}
              onClick={() => { setView(id); setFilter(""); }}><Icon size={16}/>{title}</button>)}</div>
            <div className="filters">
              {pick && <select aria-label={`Filter by ${view}`} value={filter} onChange={e => setFilter(e.target.value)}><option value="">All {view === "process" ? "processes" : view === "employee" ? "employees" : `${view}s`}</option>
                {pick.map(row => <option key={row.id} value={row.id}>{label(row)}</option>)}</select>}
              <select aria-label="Filter by day" value={dayFocus} onChange={e => setDayFocus(e.target.value)}><option value="">All dates</option>{data.days.map(day => <option key={day} value={day}>{dates(day, { weekday: "short", day: "numeric", month: "short" })}</option>)}</select>
              <div className="legend">{personView ? <><span><i className="work"/> Working</span><span><i className="off"/> Off</span><span><i className="leave"/> Leave / comp-off</span></> :
                <><span><i className="work"/> Covered</span><span><i className="gap-dot"/> Gap</span><span><i className="off"/> Closed</span></>}</div>
              <button onClick={() => setShowIssues(value => !value)}><AlertTriangle size={15}/>{showIssues ? "Hide issues" : "Review issues"}</button>
            </div>
            {showIssues && <div className="issues">{data.status === "Unscheduled" ? <p>Generate the roster to review coverage.</p> :
              <><p>{gaps.length} coverage gaps, {conflicts.length} hard conflicts, {preferences.length} preference overrides.</p>{[...gaps, ...conflicts, ...preferences].map(issueButton)}</>}</div>}
            <div className="table-scroll"><table>
              <thead><tr><th>{personView ? "Employee" : "Brand / process"}</th>{days.map(day => <th key={day} className="date-head"><span>{dates(day, { weekday: "short" })}</span>{day.slice(8)}</th>)}</tr></thead>
              <tbody>{rows?.map(row => <tr key={row.id}>
                <th scope="row"><strong>{personView ? label(row) : label(byId(config.brands, row.brand))}</strong><small>{personView ? label(byId(config.pods, row.pod)) : label(byId(config.processes, row.process))}</small></th>
                {days.map(day => {
                  if (personView) {
                    const key = `${row.id}:${day}`;
                    const status = index.statusMap.get(key) ?? "Unscheduled";
                    const jobs = index.assignments.get(key) ?? [];
                    const style = status === "Working" ? "work" : ["Weekly off", "Public holiday", "Unscheduled"].includes(status) ? "off" : "leave";
                    const description = [status, ...jobs.map(job => requirementName(config, job))].join(" · ");
                    return <td key={day}><span className={`cell ${style}`} title={description} aria-label={description}>{status === "Working" ? jobs.length : status === "Weekly off" ? "Off" : status === "Public holiday" ? "Hol" : status === "Unscheduled" ? "·" : status === "Comp-off" ? "CO" : status === "Unavailable" ? "NA" : "Lv"}</span>
                      {dayFocus && jobs.length > 0 && <div className="day-jobs">{jobs.map((job, i) => <button key={`${job}-${i}`} disabled={!byId(config.requirements, job)} onClick={() => void openEdit({ day, requirement: job })}>{requirementName(config, job)}</button>)}</div>}</td>;
                  }
                  const cell = index.cellMap.get(`${row.id}:${day}`);
                  const count = cell?.employees.length ?? 0;
                  const minimum = cell?.minimum ?? 0;
                  const names = cell?.employees.map(id => person(config, id)).join(", ");
                  return <td key={day}>{minimum ? <><button className={`cell ${count < minimum ? "gap-cell" : "work"}`} title={`${count}/${minimum} · ${names || "Unfilled"}`}
                    aria-label={`${requirementName(config, row.id)}, ${day}, ${count} of ${minimum} staff`} onClick={() => void openEdit({ day, requirement: row.id })}>{count}/{minimum}</button>
                    {dayFocus && names && <span className="day-names">{names}</span>}</> : <span className="cell off" title="Closed">—</span>}</td>;
                })}</tr>)}</tbody>
            </table></div>
            <div className="panel-foot">{rows?.length ?? 0} {personView ? "employees" : "coverage rules"} · {days.length} {days.length === 1 ? "day" : "days"}{data.solver && ` · Solver ${data.solver.toLowerCase()}`}</div>
          </section>
        </>}
        {data && screen === "settings" && <ConfigurationPanel data={data} busy={busy} fault={fault} change={body => run(`/api/config?month=${month}`, body, "Configuration updated and roster validated.")}/>}
        {screen === "activity" && <section className="panel"><div className="panel-head"><h2>Recent changes</h2></div><div className="record-list">
          {events.length === 0 && <p>No changes recorded yet.</p>}{events.map(event => <div className="record" key={event.revision}><strong>{event.action}</strong><span>{Object.values(event.details).join(" · ")}</span><time>{new Date(event.created).toLocaleString()}</time></div>)}</div></section>}
      </div>
    </main>
    {edit && data && config && <div className="overlay"><section className="dialog" role="dialog" aria-modal="true" aria-label="Edit assignment">
      <div className="dialog-head"><h2>Edit assignment</h2><button className="icon" aria-label="Close assignment editor" onClick={() => { setEdit(undefined); setFault(""); }}><X size={20}/></button></div>
      <p>{requirementName(config, edit.requirement)} · {dates(edit.day, { weekday: "short", month: "long", day: "numeric" })}</p>
      <h3>Assigned employees</h3>
      <div className="staff-list">{[...new Set([...staff, ...config.allocations.filter(row => row.requirement === edit.requirement).map(row => String(row.employee))])].map(id =>
        <label className="check" key={id}><input type="checkbox" checked={staff.includes(id)} onChange={() => toggleStaff(id)}/>{person(config, id)}</label>)}</div>
      <h3>Available backups</h3>
      <div className="backups">{candidates.length ? candidates.map(candidate => <button key={candidate.employee} onClick={() => toggleStaff(candidate.employee)}>
        {person(config, candidate.employee)} · {candidate.role}{candidate.preferred_off ? " · Prefers off" : ""} {staff.includes(candidate.employee) && "✓"}</button>) : <p>No eligible direct replacements in the current roster.</p>}</div>
      {fault && <p role="alert" className="notice error">{fault}</p>}
      {preview && <p className={`notice ${preview.edit_errors?.length ? "error" : ""}`}>{preview.edit_errors?.length ?
        preview.edit_errors.map(issue => issue.message).join(" · ") : `Preview · ${preview.issues.filter(i => i.kind === "gap").length} coverage gaps across the month.`}</p>}
      <div className="dialog-actions"><button disabled={busy} onClick={async () => setPreview(await run(`${operation}/edit`, { ...edit, employees: staff, preview: true }))}>Validate edit</button>
        <button className="primary" disabled={busy || !preview || Boolean(preview.edit_errors?.length)} onClick={async () => {
          if (await run(`${operation}/edit`, { ...edit, employees: staff }, "Assignment updated.")) setEdit(undefined);
        }}>Save assignment</button></div></section></div>}
    {repair && <div className="overlay"><section className="dialog" role="dialog" aria-modal="true" aria-label="Repair dates">
      <div className="dialog-head"><h2>Repair dates</h2><button className="icon" aria-label="Close repair" onClick={() => { setRepair(undefined); setFault(""); }}><X size={20}/></button></div>
      <p>Recalculate coverage for these dates while preserving the rest of the roster.</p>
      <form onSubmit={async e => { e.preventDefault(); setPreview(await run(`${operation}/generate`, { ...repair, preview: true })); }}>
        <div className="form-grid dates">{(["start", "end"] as const).map(key => <label key={key}>{key === "start" ? "Start date" : "End date"}
          <input type="date" required min={data?.days[0]} max={data?.days.at(-1)} value={repair[key]} onChange={e => { setRepair({ ...repair, [key]: e.target.value }); setPreview(undefined); }}/></label>)}</div>
        {fault && <p role="alert" className="notice error">{fault}</p>}
        {preview && <p className="notice">Coverage gaps across this month · {gaps.length} → {preview.issues.filter(i => i.kind === "gap").length}</p>}
        <div className="dialog-actions"><button disabled={busy} type="submit">Preview repair</button>
          <button type="button" className="primary" disabled={busy || !preview} onClick={async () => {
            if (await run(`${operation}/generate`, repair, "Selected dates repaired.")) setRepair(undefined);
          }}>Apply repair</button></div>
      </form></section></div>}
    {access && <div className="overlay"><section className="dialog" role="dialog" aria-modal="true" aria-label="Workspace access">
      <div className="dialog-head"><h2>Workspace access</h2><button className="icon" aria-label="Close access" onClick={() => setAccess(false)}><X size={20}/></button></div>
      <form onSubmit={e => { e.preventDefault(); const value = String(new FormData(e.currentTarget).get("token") ?? ""); sessionStorage.setItem("datastraw-admin", value); setToken(value); setAccess(false); }}>
        <label>Admin token<input name="token" type="password" defaultValue={token}/></label><div className="dialog-actions"><button className="primary">Continue</button></div></form>
    </section></div>}
  </div>;
}
