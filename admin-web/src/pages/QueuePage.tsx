import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { CaseRow, CaseRowsSkeleton } from "../components/ui";
import type { Category, Department, Grievance } from "../lib/api";
import { isAutoRouted, needsOfficerDecision } from "../lib/plainEnglish";

interface QueuePageProps {
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  initialDeptFilter?: string;
  initialSearch?: string;
  onSelectTicket: (ticket: Grievance) => void;
}

const VIEWS: Array<{ id: string; label: string; test: (g: Grievance) => boolean }> = [
  { id: "all", label: "All complaints", test: () => true },
  { id: "waiting", label: "Waiting for you", test: needsOfficerDecision },
  { id: "critical", label: "Critical", test: (g) => g.priority === "CRITICAL" },
  { id: "sensitive", label: "Identity protected", test: (g) => g.sensitive || g.identity_hiding },
  { id: "late", label: "Late or at risk", test: (g) => g.sla_alert_status !== "NONE" },
  { id: "disputed", label: "Reopened by citizen", test: (g) => g.status === "Disputed" },
  { id: "auto", label: "Sent automatically", test: isAutoRouted },
  { id: "done", label: "Fixed or closed", test: (g) => ["Resolved", "Closed", "Auto-Resolved"].includes(g.status) },
];

// Filters survive opening a case and coming back.
let lastFilters = { search: "", dept: "", view: "all" };

export function QueuePage({
  queue,
  loading,
  categories,
  departments,
  initialDeptFilter = "",
  initialSearch = "",
  onSelectTicket,
}: QueuePageProps) {
  const [search, setSearch] = useState(initialSearch || lastFilters.search);
  const [dept, setDept] = useState(initialDeptFilter || lastFilters.dept);
  const [view, setView] = useState(lastFilters.view);
  const query = useDeferredValue(search.trim().toLowerCase());

  useEffect(() => {
    lastFilters = { search, dept, view };
  }, [search, dept, view]);

  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);

  const shown = useMemo(() => {
    const test = VIEWS.find((v) => v.id === view)?.test ?? (() => true);
    return queue.filter(
      (g) =>
        test(g) &&
        (!dept || g.department_id === dept) &&
        (!query ||
          [
            g.grievance_id,
            g.ai_summary,
            g.english_complaint_text,
            g.raw_complaint_text,
            g.broad_location_taluka,
            g.broad_location_locality,
            g.assigned_officer,
            catMap.get(g.category_id)?.subcategory,
            deptMap.get(g.department_id)?.department_name,
          ]
            .join(" ")
            .toLowerCase()
            .includes(query))
    );
  }, [queue, view, dept, query, catMap, deptMap]);

  const filtered = Boolean(search || dept || view !== "all");
  const clear = () => {
    setSearch("");
    setDept("");
    setView("all");
  };

  return (
    <div className="space-y-6">
      <h1 className="page-title">Complaints</h1>

      <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_14rem_16rem]">
        <div className="relative">
          <label htmlFor="queue-search" className="sr-only">
            Search complaints
          </label>
          <input
            id="queue-search"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && e.currentTarget.blur()}
            placeholder="Search by problem, place or ticket number"
            className="field pr-12"
          />
          {!search && <kbd className="pointer-events-none absolute right-2 top-2 max-lg:hidden">/</kbd>}
        </div>
        <select aria-label="Show" value={view} onChange={(e) => setView(e.target.value)} className="field">
          {VIEWS.map((v) => (
            <option key={v.id} value={v.id}>
              {v.label} ({queue.filter(v.test).length})
            </option>
          ))}
        </select>
        <select aria-label="Department" value={dept} onChange={(e) => setDept(e.target.value)} className="field">
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.department_id} value={d.department_id}>
              {d.department_name}
            </option>
          ))}
        </select>
      </div>

      <section className="panel overflow-hidden" aria-label="Complaints, most urgent first">
        <div className="flex min-h-12 items-center justify-between border-b border-slate-200 px-6 text-sm text-slate-600">
          <span aria-live="polite">
            {loading ? "Loading" : filtered ? `${shown.length} of ${queue.length}` : `${queue.length}, most urgent first`}
          </span>
          {filtered && (
            <button type="button" className="btn btn-quiet" onClick={clear}>
              Clear filters
            </button>
          )}
        </div>
        {loading ? (
          <CaseRowsSkeleton rows={6} />
        ) : shown.length === 0 ? (
          <div className="px-6 py-10">
            <p className="font-semibold">{filtered ? "No complaint matches" : "No complaints yet"}</p>
            <p className="mt-1 text-sm text-slate-600">
              {filtered
                ? "Try a shorter word, or clear the filters."
                : "When a citizen files one in the app, it appears here straight away."}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-200">
            {shown.map((g) => (
              <CaseRow
                key={g.grievance_id}
                ticket={g}
                category={catMap.get(g.category_id)}
                department={deptMap.get(g.department_id)}
                onOpen={() => onSelectTicket(g)}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
