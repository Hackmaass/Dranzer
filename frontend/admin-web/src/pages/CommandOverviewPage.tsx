import { useEffect, useMemo, useState } from "react";
import { DistrictCharts } from "../components/DistrictCharts";
import { DistrictMap } from "../components/DistrictMap";
import type { AdminTab } from "../lib/pages";
import { NextUp } from "../components/NextUp";
import { Road } from "../components/ui";
import { api, type Category, type CommandAnalytics, type Department, type Grievance } from "../lib/api";
import { isAutoRouted, isDone, isLate, needsOfficerDecision } from "../lib/plainEnglish";
import { VIEWS } from "./QueuePage";

interface CommandOverviewPageProps {
  token: string;
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onNavigateTab: (tab: AdminTab) => void;
  onOpenFilteredQueue: (filters: { dept?: string; search?: string; view?: string }) => void;
}

export function CommandOverviewPage({
  token,
  queue,
  loading,
  categories,
  departments,
  onSelectTicket,
  onNavigateTab,
  onOpenFilteredQueue,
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
  const late = open.filter(isLate).length;
  const autoRouted = queue.filter(isAutoRouted).length;

  const [chosen, setChosen] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const here = chosen ? waiting.filter((g) => g.broad_location_taluka === chosen) : waiting;

  return (
    <>
      <div className="today">
        <header className="today-head">
          <h1 className="text-[2.25rem] font-bold leading-[1.1] tracking-[-0.03em]">
            {loading
              ? "Checking complaints"
              : waiting.length === 0
                ? "Nothing is waiting for you"
                : `${waiting.length} complaint${waiting.length === 1 ? "" : "s"} waiting for you`}
          </h1>
          <p className="mt-3 min-h-6 text-base">
            {!loading && (
              <>
                {critical > 0 && <strong className="font-bold text-rose-700">{critical} critical. </strong>}
                {disputed > 0 && <strong className="font-bold text-amber-800">{disputed} reopened by the citizen. </strong>}
                {late > 0 && (
                  <button type="button" className="mr-1 min-h-6 font-semibold underline underline-offset-4" onClick={() => onOpenFilteredQueue({ view: "late" })}>
                    {late} late or may run late.
                  </button>
                )}
              </>
            )}
          </p>
          {!loading && queue.length > 0 && (
            /* Each complaint is in one of these only. The paint is the key of the map as well. */
            <ul className="mt-6 max-w-xs">
              {VIEWS.filter((v) => ["waiting", "working", "done"].includes(v.id)).map((v) => (
                <li key={v.id}>
                  <button type="button" className="tally" onClick={() => onOpenFilteredQueue({ view: v.id })}>
                    <span className="tally-paint" data-paint={v.id} aria-hidden="true" />
                    <span>{v.label}</span>
                    <b>{queue.filter(v.test).length}</b>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {autoRouted > 0 && <p className="mt-4 max-w-xs text-sm text-slate-600">{autoRouted} went to departments automatically, by the official rules.</p>}
        </header>

        <section className="today-map" aria-label="Where they are">
          <DistrictMap open={open} lit={lit} chosen={chosen} onChoose={setChosen} />
          <p className="absolute bottom-4 right-5 flex min-h-11 items-center gap-4 text-sm" role="status">
            {chosen && (
              <>
                <span>
                  <strong className="font-bold">{chosen}</strong>, {here.length} waiting for you
                </span>
                <button type="button" className="btn" onClick={() => setChosen(null)}>
                  Show the whole district
                </button>
              </>
            )}
          </p>
        </section>

        <NextUp
          key={chosen ?? ""}
          cases={here}
          loading={loading}
          empty={chosen ? "The open complaints here are being worked on." : "New complaints appear here on their own, most urgent first."}
          categories={catMap}
          departments={deptMap}
          onOpen={onSelectTicket}
          onPoint={(g) => setLit(g?.broad_location_taluka ?? null)}
          onAll={() => onOpenFilteredQueue(chosen ? { search: chosen, view: "waiting" } : { view: "waiting" })}
        />
      </div>

      <div className="sheet space-y-14 py-12">
      {open.length > 0 && (
        <Road
          cases={open}
          nameOf={(g) => catMap.get(g.category_id)?.subcategory || g.category_id}
          onOpen={onSelectTicket}
          onMore={() => onNavigateTab("queue")}
        />
      )}

      {analytics && (
        <DistrictCharts
          analytics={analytics}
          onOpenDepartment={(deptId) => onOpenFilteredQueue({ dept: deptId })}
          onOpenTaluka={(taluka) => onOpenFilteredQueue({ search: taluka })}
          onSeeDelays={() => onNavigateTab("sla")}
        />
      )}
      </div>
    </>
  );
}
