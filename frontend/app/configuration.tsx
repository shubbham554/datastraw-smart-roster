"use client";
import { useState } from "react";
import { Plus, X } from "lucide-react";
import { byId, Collection, Config, Item, label, person, requirementName, Workspace } from "./types";

const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const collections: Record<Collection, string> = {
  employees: "Employees", pods: "Pods", brands: "Brands", processes: "Processes",
  requirements: "Coverage rules", allocations: "Allocations", holidays: "Public holidays", absences: "Absences",
};
type Field = { key: string; title: string; kind?: "number" | "date" | "ref" | "select" | "week" | "minima" | "check"; ref?: Collection; options?: [string, string][]; optional?: boolean; min?: number; max?: number };
const name: Field = { key: "name", title: "Name" };
const reference = (key: string, title: string, ref: Collection, optional = false): Field => ({ key, title, kind: "ref", ref, optional });
const fields: Record<Collection, Field[]> = {
  employees: [name, reference("pod", "Pod", "pods"), { key: "fixed_off", title: "Fixed weekly offs", kind: "week" },
    { key: "preferred_off", title: "Preferred days off", kind: "week" }, { key: "max_days_per_week", title: "Maximum days per week", kind: "number", min: 1, max: 7 },
    { key: "works_holidays", title: "Available on public holidays", kind: "check" }],
  pods: [name, reference("lead", "Pod lead", "employees", true)],
  brands: [name, reference("pod", "Pod", "pods")],
  processes: [name],
  requirements: [reference("brand", "Brand", "brands"), reference("process", "Process", "processes"),
    { key: "calendar", title: "Operating calendar", kind: "select", options: [["always", "365 days"], ["no_holidays", "Daily except public holidays"], ["no_sundays_holidays", "Sundays and holidays closed"]] },
    { key: "minimum", title: "Minimum staff", kind: "number", min: 1, max: 50 }, { key: "day_minimum", title: "Weekday minimum overrides", kind: "minima" },
    { key: "block", title: "Shift", kind: "select", options: [["AM", "AM"], ["PM", "PM"], ["Full", "Full day"]] },
    { key: "load", title: "Capacity used per employee (%)", kind: "number", min: 1, max: 100 }],
  allocations: [reference("employee", "Employee", "employees"), reference("requirement", "Coverage rule", "requirements"),
    { key: "role", title: "Allocation role", kind: "select", options: [["Primary", "Primary"], ["Backup", "Backup"]] }],
  holidays: [name, { key: "day", title: "Date", kind: "date" }],
  absences: [reference("employee", "Employee", "employees"),
    { key: "kind", title: "Absence type", kind: "select", options: ["Planned leave", "Emergency leave", "Comp-off", "Unavailable"].map(value => [value, value]) },
    { key: "start", title: "Start date", kind: "date" }, { key: "end", title: "End date", kind: "date" }],
};
function display(config: Config, collection: Collection, row: Item) {
  if (collection === "requirements") return requirementName(config, row.id);
  if (collection === "allocations") return `${person(config, String(row.employee))} · ${requirementName(config, String(row.requirement))}`;
  if (collection === "absences") return `${person(config, String(row.employee))} · ${row.kind}`;
  return label(row);
}
function details(config: Config, collection: Collection, row: Item) {
  if (collection === "allocations") return String(row.role);
  if (collection === "absences") return `${row.start} → ${row.end}`;
  if (collection === "holidays") return String(row.day);
  if (collection === "requirements") return `${fields.requirements[2].options?.find(([value]) => value === row.calendar)?.[1]} · ${row.block} · Min ${row.minimum}`;
  if (collection === "pods") return row.lead ? `Lead · ${person(config, String(row.lead))}` : "Lead unassigned";
  if (row.pod) return label(byId(config.pods, row.pod));
  return "";
}

export default function ConfigurationPanel({ data, busy, fault, change }: {
  data: Workspace; busy: boolean; fault: string; change: (body: Record<string, unknown>) => Promise<Workspace | undefined>;
}) {
  const [collection, setCollection] = useState<Collection>("employees");
  const [editing, setEditing] = useState<Item>();
  const [existing, setExisting] = useState(false);
  const [preview, setPreview] = useState<Workspace>();
  const [remove, setRemove] = useState(false);
  const [search, setSearch] = useState("");
  function open(row?: Item) {
    const empty: Item = { id: "" };
    for (const field of fields[collection]) {
      empty[field.key] = field.options?.[0][0] ?? (field.kind === "number" ? ({ minimum: 1, load: 100, max_days_per_week: 6 })[field.key] : field.kind === "check" ? true : field.kind === "week" ? [] : field.kind === "minima" ? {} : "");
    }
    setEditing(row ? { ...row } : empty);
    setExisting(Boolean(row));
    setPreview(undefined);
    setRemove(false);
  }
  function setField(key: string, value: unknown) {
    setEditing(old => old && { ...old, [key]: value });
    setPreview(undefined);
  }
  async function submit(isPreview: boolean, deletion = remove) {
    if (!editing) return;
    const record = { ...editing, id: editing.id || crypto.randomUUID() };
    const result = await change({ collection, preview: isPreview, ...(deletion ? { remove_id: editing.id } : { record }) });
    if (result && isPreview) {
      setPreview(result);
      if (!deletion) setEditing(record);
    }
    if (result && !isPreview) setEditing(undefined);
  }
  const cfg = data.config;
  return <section className="panel config-panel">
    <div className="panel-head"><div><h2>Workspace settings</h2><p>Maintain your team, coverage rules, and availability.</p></div></div>
    <div className="config-nav" aria-label="Configuration sections">{Object.entries(collections).map(([key, title]) =>
      <button key={key} className={collection === key ? "selected" : ""} onClick={() => { setCollection(key as Collection); setSearch(""); }}>{title}</button>)}</div>
    <div className="panel-head"><input aria-label="Search records" placeholder={`Search ${collections[collection].toLowerCase()}`} value={search} onChange={e => setSearch(e.target.value)} />
      <button className="primary" onClick={() => open()}><Plus size={16}/> New record</button></div>
    <div className="record-list">{cfg[collection].filter(row => display(cfg, collection, row).toLowerCase().includes(search.toLowerCase())).map(row =>
      <button className="record" key={row.id} onClick={() => open(row)}><strong>{display(cfg, collection, row)}</strong><span>{details(cfg, collection, row)}</span><span className="edit-label">Edit →</span></button>)}</div>
    {editing && <div className="overlay"><section className="dialog" role="dialog" aria-modal="true" aria-label="Edit configuration">
      <div className="dialog-head"><h2>{existing ? "Edit" : "Add"} · {collections[collection]}</h2><button aria-label="Close settings editor" className="icon" onClick={() => setEditing(undefined)}><X size={20}/></button></div>
      <form onSubmit={e => { e.preventDefault(); void submit(true, false); }}>
        <div className="form-grid">{fields[collection].map(field => {
          const current = editing[field.key];
          if (field.kind === "week") return <fieldset key={field.key}><legend>{field.title}</legend>{weekdays.map((day, i) =>
            <label className="check" key={day}><input type="checkbox" checked={(current as number[]).includes(i)} onChange={e => setField(field.key, e.target.checked ? [...current as number[], i] : (current as number[]).filter(d => d !== i))}/>{day}</label>)}</fieldset>;
          if (field.kind === "minima") return <fieldset key={field.key}><legend>{field.title}</legend><div className="minima">{weekdays.map((day, i) =>
            <label key={day}>{day}<input type="number" min={0} max={50} placeholder="—" value={(current as Record<number, number>)[i] ?? ""} onChange={e => {
              const next = { ...current as Record<number, number> };
              if (e.target.value === "") delete next[i]; else next[i] = Number(e.target.value);
              setField(field.key, next);
            }}/></label>)}</div></fieldset>;
          if (field.kind === "check") return <label key={field.key} className="check"><input type="checkbox" checked={Boolean(current)} onChange={e => setField(field.key, e.target.checked)}/>{field.title}</label>;
          return <label key={field.key}>{field.title}
            {field.ref || field.options ? <select aria-label={field.title} required={!field.optional} value={String(current ?? "")} onChange={e => setField(field.key, e.target.value)}>
              {field.ref && <option value="">{field.optional ? "None" : "Select…"}</option>}
              {(field.ref ? cfg[field.ref].map(row => [row.id, display(cfg, field.ref!, row)]) : field.options)?.map(([id, title]) => <option key={id} value={id}>{title}</option>)}
            </select> : <input required type={field.kind ?? "text"} min={field.min} max={field.max} value={String(current ?? "")} onChange={e => setField(field.key, field.kind === "number" ? e.target.value === "" ? "" : Number(e.target.value) : e.target.value)} />}
          </label>;
        })}</div>
        {fault && <p role="alert" className="notice error">{fault}</p>}
        {preview && <p className="notice">Preview for the selected month · {preview.issues.filter(i => i.kind === "gap").length} coverage gaps, {preview.issues.filter(i => i.kind === "invalid").length} hard conflicts. {remove ? "This record will be removed." : ""}</p>}
        <div className="dialog-actions">
          {existing && <button type="button" className="danger" disabled={busy} onClick={() => { setRemove(true); setPreview(undefined); void submit(true, true); }}>Preview removal</button>}
          <button type="submit" disabled={busy} onClick={() => setRemove(false)}>Preview change</button>
          {preview && <button type="button" className="primary" disabled={busy} onClick={() => void submit(false)}>{remove ? "Remove record" : "Save change"}</button>}
        </div>
      </form>
    </section></div>}
  </section>;
}
