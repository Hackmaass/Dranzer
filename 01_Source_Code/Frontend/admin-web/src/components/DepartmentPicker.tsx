import { useEffect, useState } from "react";
import { type Department, type Grievance, type Officer } from "../lib/api";
import { extensions } from "../lib/extensions";
import { isDone } from "../lib/plainEnglish";

const KEPT = "takrarsathi_department";
export const mayPick = (officer: Officer) => officer.role === "district_head" || officer.role === "grievance_officer";

/** The department that a supervisor looks at. A department that the present rules do not know counts as "all". */
export function useDepartment(officer: Officer, departments: Department[]) {
  const [id, setId] = useState(() => sessionStorage.getItem(KEPT) ?? "");
  const pick = (next: string) => {
    sessionStorage.setItem(KEPT, next);
    setId(next);
  };
  return { chosen: mayPick(officer) ? departments.find((d) => d.department_id === id) : undefined, pick };
}

/** Only for the two roles that see the whole district. What anybody may read is decided by the server. */
export function DepartmentPicker({ departments, chosen, cases, onPick }: { departments: Department[]; chosen?: Department; cases: Grievance[]; onPick: (id: string) => void }) {
  const open = new Map<string, number>();
  for (const g of cases) if (!isDone(g)) open.set(g.department_id, (open.get(g.department_id) ?? 0) + 1);
  return (
    <div className="picker">
      <label className="flex min-w-0 items-center gap-3">
        <span className="font-semibold max-sm:sr-only">Department</span>
        <select id="department-picker" className="field min-w-0" value={chosen?.department_id ?? ""} onChange={(event) => onPick(event.target.value)}>
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.department_id} value={d.department_id}>
              {d.department_name}{open.get(d.department_id) ? ` (${open.get(d.department_id)} open)` : ""}
            </option>
          ))}
        </select>
      </label>
      {chosen && (
        <button type="button" className="btn btn-quiet whitespace-nowrap" onClick={() => onPick("")}>Show all</button>
      )}
    </div>
  );
}

/** What the desk page of a department leaves out, because its work is over or lies with somebody else. */
export function DepartmentNumbers({ token, department, queue, onDelays, onDone }: { token: string; department: Department; queue: Grievance[]; onDelays: () => void; onDone: () => void }) {
  const [more, setMore] = useState<{ up: number; tasks: number } | null>(null);
  const id = department.department_id;
  useEffect(() => {
    let active = true;
    const mine = new Set(queue.map((g) => g.grievance_id));
    Promise.all([extensions.escalated(token), extensions.openTasks(token)]).then(
      ([up, tasks]) => active && setMore({ up: up.filter((row) => mine.has(row.grievance_id)).length, tasks: tasks.filter((task) => task.department_id === id).length }),
      () => active && setMore(null)
    );
    return () => {
      active = false;
    };
  }, [token, id, queue]);
  const rows: Array<[string, number | undefined, () => void]> = [
    ["Passed up to a higher officer", more?.up, onDelays],
    ["Open tasks shared with other offices", more?.tasks, onDelays],
    ["Waiting for the citizen's answer", queue.filter((g) => isDone(g) && g.status !== "Closed").length, onDone],
    ["Closed", queue.filter((g) => g.status === "Closed").length, onDone],
  ];
  return (
    <section className="panel board-part" aria-label="Also in this department">
      <h2 className="text-base font-bold">Also in this department</h2>
      <ul className="mt-2 divide-y divide-slate-200 text-sm">
        {rows.map(([name, n, open]) => (
          <li key={name}>
            <button type="button" className="flex min-h-11 w-full items-center justify-between gap-4 py-2 text-left hover:underline" onClick={open}>
              <span>{name}</span>
              <span className="font-semibold tabular-nums">{n ?? "?"}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
