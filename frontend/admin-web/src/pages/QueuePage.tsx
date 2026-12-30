import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { Segments } from "../components/Segments";
import { CaseColumns, CaseRow, CaseRowsSkeleton } from "../components/ui";
import type { Category, Department, Grievance } from "../lib/api";
import { isAutoRouted, isDone, isLate, needsOfficerDecision } from "../lib/plainEnglish";

interface QueuePageProps {
  /** In the order of `inOrder`. */
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  /** The case that stands open beside the list. */
  openId?: string;
  /** The list is a narrow pane beside the case. */
  slim: boolean;
  onSelectTicket: (ticket: Grievance) => void;
  /** What the list shows now, so that "next" means the next one in it. */
  onShown: (ids: string[]) => void;
}

export const VIEWS: Array<{ id: string; label: string; test: (g: Grievance) => boolean }> = [
  { id: "all", label: "All", test: () => true },
  { id: "waiting", label: "Waiting for you", test: needsOfficerDecision },
  { id: "working", label: "Work is going on", test: (g) => !isDone(g) && !needsOfficerDecision(g) },
  { id: "critical", label: "Critical", test: (g) => g.priority === "CRITICAL" },
  { id: "sensitive", label: "Private", test: (g) => g.sensitive || g.identity_hiding },
  { id: "late", label: "Late or at risk", test: isLate },
  { id: "disputed", label: "Reopened by citizen", test: (g) => g.status === "Disputed" },
  { id: "auto", label: "Sent automatically", test: isAutoRouted },
  { id: "done", label: "Fixed or closed", test: isDone },
];

const PARTS = ["Waiting for you", "Work is going on", "Fixed or closed"];
const partOf = (g: Grievance) => (isDone(g) ? 2 : needsOfficerDecision(g) ? 0 : 1);
/** What needs a person comes first. Inside each part the server's order stays: danger, then the deadline. */
export const inOrder = (queue: Grievance[]) => [...queue].sort((a, b) => partOf(a) - partOf(b));

// Filters survive opening a case and coming back.
const NO_FILTERS = { search: "", dept: "", view: "all" };
let lastFilters = NO_FILTERS;
/** What the list shows when it opens next. */
export const filterQueue = (filters: Partial<typeof NO_FILTERS>) => {
  lastFilters = { ...NO_FILTERS, ...filters };
};

export function QueuePage({
  queue,
  loading,
  categories,
  departments,
  openId,
  slim,
  onSelectTicket,
  onShown,
}: QueuePageProps) {
  const [search, setSearch] = useState(lastFilters.search);
  const [dept, setDept] = useState(lastFilters.dept);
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

  useEffect(() => onShown(shown.map((g) => g.grievance_id)), [shown, onShown]);

  // The open case stays in sight when the officer goes on with the keys.
  useEffect(() => {
    if (openId) document.querySelector('[data-case-row][aria-current="true"]')?.scrollIntoView({ block: "nearest" });
  }, [openId]);

  const filtered = Boolean(search || dept || view !== "all");
  const clear = () => {
    setSearch("");
    setDept("");
    setView("all");
  };
  const views = VIEWS.map((v) => ({ ...v, n: queue.filter(v.test).length })).filter((v) => v.n > 0 || v.id === "all" || v.id === view);
  const parts = PARTS.map((title, i) => ({ title, cases: shown.filter((g) => partOf(g) === i) })).filter((part) => part.cases.length);

  const find = (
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
        placeholder={slim ? "Search" : "Search by problem, place or number"}
        className={`field ${slim ? "" : "pr-12"}`}
      />
      {!search && !slim && <kbd className="pointer-events-none absolute right-2 top-2 max-lg:hidden">/</kbd>}
    </div>
  );
  const list = loading ? (
    <CaseRowsSkeleton rows={6} />
  ) : shown.length === 0 ? (
    <div className="px-4 py-12">
      <p className="font-semibold">{filtered ? "No complaint matches" : "No complaints yet"}</p>
      <p className="mt-1 text-sm text-slate-600">
        {filtered ? "Try a shorter word, or clear the filters." : "When a citizen files one in the app, it appears here straight away."}
      </p>
      {filtered && (
        <button type="button" className="btn mt-4" onClick={clear}>
          Clear filters
        </button>
      )}
    </div>
  ) : (
    parts.map(({ title, cases }) => (
      <section key={title} aria-label={title}>
        <h2 className={`part ${slim ? "part--slim" : ""}`}>
          <span className="tag" data-paint={["waiting", "working", "done"][PARTS.indexOf(title)]}>
            {title}
          </span>
          <span className="font-bold tabular-nums">{cases.length}</span>
        </h2>
        <div className="divide-y divide-slate-200">
          {cases.map((g) => (
            <CaseRow
              key={g.grievance_id}
              ticket={g}
              category={catMap.get(g.category_id)}
              department={deptMap.get(g.department_id)}
              slim={slim}
              current={g.grievance_id === openId}
              onOpen={() => onSelectTicket(g)}
            />
          ))}
        </div>
      </section>
    ))
  );

  const departmentField = departments.length === 1 ? null : (
    <select aria-label="Department" value={dept} onChange={(e) => setDept(e.target.value)} className="field">
      <option value="">All departments</option>
      {departments.map((d) => (
        <option key={d.department_id} value={d.department_id}>
          {d.department_name}
        </option>
      ))}
    </select>
  );

  if (slim)
    return (
      <>
        <div className="pane-head space-y-2">
          {find}
          <div className="grid grid-cols-2 gap-2">
            <select aria-label="Show" className="field" value={view} onChange={(e) => setView(e.target.value)}>
              {views.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.label} ({v.n})
                </option>
              ))}
            </select>
            {departmentField}
          </div>
        </div>
        <p className="sr-only" aria-live="polite">{loading ? "Loading" : `${shown.length} of ${queue.length} complaints`}</p>
        <section aria-label="Complaints, most urgent first">{list}</section>
      </>
    );

  return (
    <div className="sheet space-y-4 pt-3">
      <header className="room">
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
      <h1 className="page-title">Complaints</h1>

      <div className="grid min-w-0 grow gap-2 max-md:w-full sm:grid-cols-[minmax(0,1fr)_16rem] lg:max-w-[46rem]">
        {find}
        {departmentField}
      </div>
      </div>

      {/* On a phone the choices are one row to swipe, so the first complaint is on the first screen. */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
      <Segments role="group" aria-label="Show">
        {views.map((v) => (
          <button key={v.id} type="button" className="choice" aria-pressed={v.id === view} onClick={() => setView(v.id)}>
            {v.label} <span>{v.n}</span>
          </button>
        ))}
      </Segments>
        {filtered && shown.length > 0 && (
          <button type="button" className="btn btn-quiet shrink-0" onClick={clear}>
            Clear filters
          </button>
        )}
      </div>
      </header>

      <p className="sr-only" aria-live="polite">
        {loading ? "Loading" : `${shown.length} of ${queue.length} complaints`}
      </p>
      <section className="panel @container" aria-label="Complaints, most urgent first">
        {shown.length > 0 && <CaseColumns />}
        {list}
      </section>
    </div>
  );
}
