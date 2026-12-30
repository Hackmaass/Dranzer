import { useEffect, useMemo, useState } from "react";
import { Deadlines, Strip } from "../components/Charts";
import { DistrictCharts } from "../components/DistrictCharts";
import { DistrictMap } from "../components/DistrictMap";
import { NextUp } from "../components/NextUp";
import { api, type Category, type CommandAnalytics, type Department, type Grievance } from "../lib/api";
import { GUIDED } from "../lib/guided";
import type { AdminTab } from "../lib/pages";
import { isAutoRouted, isDone, isLate, isOverdue, needsOfficerDecision } from "../lib/plainEnglish";

interface CommandOverviewPageProps {
  token: string;
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onNavigateTab: (tab: AdminTab) => void;
  onOpenFilteredQueue: (filters: { dept?: string; search?: string; view?: string }) => void;
  runningDemo: boolean;
  onRunDemo: () => void;
}

/** How many talukas stand beside the map. All of them are on the map. */
const PLACES = 7;

export function CommandOverviewPage({
  token,
  queue,
  loading,
  categories,
  departments,
  onSelectTicket,
  onNavigateTab,
  onOpenFilteredQueue,
  runningDemo,
  onRunDemo,
}: CommandOverviewPageProps) {
  const [analytics, setAnalytics] = useState<CommandAnalytics | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getAnalytics(token)
      .then((data) => active && setAnalytics(data))
      .catch(() => {
        // The worklist above does not depend on analytics.
      });
    return () => {
      active = false;
    };
  }, [token, queue.length]);

  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);
  // The server already orders by danger and deadline.
  const waiting = useMemo(() => queue.filter(needsOfficerDecision), [queue]);
  const critical = waiting.filter((g) => g.priority === "CRITICAL").length;
  const disputed = queue.filter((g) => g.status === "Disputed").length;

  const open = useMemo(() => queue.filter((g) => !isDone(g)), [queue]);
  const late = open.filter(isOverdue).length;
  const soon = open.filter(isLate).length - open.filter((g) => isLate(g) && isOverdue(g)).length;
  const working = open.length - waiting.length;
  const done = queue.length - open.length;
  const autoRouted = queue.filter(isAutoRouted).length;

  const [chosen, setChosen] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const here = chosen ? waiting.filter((g) => g.broad_location_taluka === chosen) : waiting;
  const places = useMemo(() => {
    const found = new Map<string, number>();
    for (const g of open) found.set(g.broad_location_taluka, (found.get(g.broad_location_taluka) ?? 0) + 1);
    return [...found].sort((a, b) => b[1] - a[1]);
  }, [open]);

  const deadlines = open.length > 0 && (
    <Deadlines
      cases={open}
      nameOf={(g) => catMap.get(g.category_id)?.subcategory || g.category_id}
      onOpen={onSelectTicket}
      onMore={() => onNavigateTab("queue")}
    />
  );

  return (
    <div className="board">
      <header>
        <h1 className="board-title">
          {loading
            ? "Checking complaints"
            : waiting.length === 0
              ? "Nothing is waiting for you"
              : `${waiting.length} complaint${waiting.length === 1 ? "" : "s"} waiting for you`}
        </h1>
        <p className="mt-1 min-h-6 text-base text-slate-600">
          {late > 0 && (
            <button type="button" className="mr-4 min-h-6 font-bold text-rose-700 pointer-coarse:min-h-11 underline underline-offset-4" onClick={() => onOpenFilteredQueue({ view: "late" })}>
              {late} late
            </button>
          )}
          {soon > 0 && (
            <button type="button" className="mr-4 min-h-6 font-bold text-amber-700 underline underline-offset-4 pointer-coarse:min-h-11" onClick={() => onOpenFilteredQueue({ view: "late" })}>
              {soon} may run late
            </button>
          )}
          {!loading && autoRouted > 0 && `${autoRouted} went to departments automatically, by the official rules.`}
        </p>
      </header>

      {!loading && queue.length === 0 && (
        <section className="first-run">
          <p>When a citizen files a complaint, it appears here straight away. Until then the numbers below are the past records.</p>
          {!GUIDED && (
            <button type="button" className="btn btn-primary min-h-12" disabled={runningDemo} onClick={onRunDemo}>
              {runningDemo ? "Creating demo cases" : "Create demo cases"}
            </button>
          )}
        </section>
      )}

      <Strip
        label="How the complaints stand"
        parts={[
          {
            key: "waiting", tone: "waiting", label: "Waiting for you", value: waiting.length, onOpen: () => onOpenFilteredQueue({ view: "waiting" }),
            foot: [critical && `${critical} critical`, disputed && `${disputed} reopened by the citizen`].filter(Boolean).join(", ") || "Check and decide",
          },
          { key: "working", tone: "working", label: "Work is going on", value: working, foot: "With the departments", onOpen: () => onOpenFilteredQueue({ view: "working" }) },
          { key: "done", tone: "done", label: "Fixed or closed", value: done, foot: `Of ${queue.length} in the list`, onOpen: () => onOpenFilteredQueue({ view: "done" }) },
        ]}
      />

      {(loading || open.length > 0) && (
        <div className="board-row board-row--next">
          {/* Without anybody waiting, the next promise is what matters. */}
          {!loading && waiting.length === 0 ? deadlines : (
            <NextUp
              key={chosen ?? ""}
              cases={here}
              loading={loading}
              empty="The open complaints here are being worked on."
              categories={catMap}
              departments={deptMap}
              onOpen={onSelectTicket}
              onPoint={(g) => setLit(g?.broad_location_taluka ?? null)}
              onAll={() => onOpenFilteredQueue(chosen ? { search: chosen, view: "waiting" } : { view: "waiting" })}
            />
          )}
          <section className="where" aria-labelledby="where-they-are">
            <div className="where-side">
              <h2 id="where-they-are" className="section-title">Where they are</h2>
              <p className="mt-1 text-sm text-slate-600" role="status">
                {chosen ? <><strong className="font-bold text-slate-900">{chosen}</strong>, {here.length} waiting for you</> : "Gold waits for you. Choose a taluka."}
              </p>
              <ul className="mt-4 grid gap-1" aria-label="Talukas with open complaints">
                {places.slice(0, PLACES).map(([name, n]) => (
                  <li key={name}>
                    <button type="button" className="place" aria-pressed={chosen === name} onClick={() => setChosen(chosen === name ? null : name)} onPointerEnter={() => setLit(name)} onPointerLeave={() => setLit(null)}>
                      <span className="truncate">{name}</span><b>{n}</b>
                    </button>
                  </li>
                ))}
                {places.length > PLACES && <li className="px-3 pt-1 text-sm text-slate-600">{places.length - PLACES} more on the map</li>}
              </ul>
              {chosen && <button type="button" className="btn mt-3" onClick={() => setChosen(null)}>Show the whole district</button>}
            </div>
            <DistrictMap open={open} lit={lit} chosen={chosen} onChoose={setChosen} />
          </section>
        </div>
      )}

      {waiting.length > 0 && deadlines}

      {analytics && (
        <DistrictCharts
          analytics={analytics}
          onOpenDepartment={(deptId) => onOpenFilteredQueue({ dept: deptId })}
          onOpenTaluka={(taluka) => onOpenFilteredQueue({ search: taluka })}
          onSeeDelays={() => onNavigateTab("sla")}
        />
      )}
    </div>
  );
}
