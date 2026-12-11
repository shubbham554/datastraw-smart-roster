export type Collection = "pods" | "brands" | "employees" | "processes" | "requirements" | "allocations" | "holidays" | "absences";
export type Item = { id: string; [key: string]: unknown };
export type Config = Record<Collection, Item[]>;
export type Assignment = { day: string; employee: string; requirement: string };
export type Cell = { day: string; requirement: string; minimum: number; employees: string[] };
export type Issue = { day: string; requirement: string; employee?: string; kind: "gap" | "invalid" | "preference"; message: string };
export type Workspace = {
  revision: number; config: Config; assignments: Assignment[]; cells: Cell[]; issues: Issue[];
  statuses: { day: string; employee: string; status: string }[]; status: string; solver: string; days: string[];
  edit_errors?: Issue[];
  requires_admin?: boolean;
};
export type Candidate = { employee: string; role: string; preferred_off: boolean; working_days: number; busiest_block: number };

export const label = (row: Item | undefined) => String(row?.name ?? row?.id ?? "Unknown");
export const byId = (list: Item[], id: unknown) => list.find(row => row.id === id);
export const requirementName = (config: Config, id: string) => {
  const row = byId(config.requirements, id);
  return row ? `${label(byId(config.brands, row.brand))} · ${label(byId(config.processes, row.process))}` : id;
};
export const person = (config: Config, id: string) => label(byId(config.employees, id)) === "Unknown" ? id : label(byId(config.employees, id));
export const dates = (day: string, options: Intl.DateTimeFormatOptions) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString("en-IN", { ...options, timeZone: "UTC" });
