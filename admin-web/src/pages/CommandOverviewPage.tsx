import { useEffect, useMemo, useState } from "react";
import { DistrictCharts } from "../components/DistrictCharts";
import type { AdminTab } from "../lib/pages";
import { CaseColumns, CaseRow, CaseRowsSkeleton, Road } from "../components/ui";
import { api, type Category, type CommandAnalytics, type Department, type Grievance } from "../lib/api";
import { isAutoRouted, isDone, needsOfficerDecision } from "../lib/plainEnglish";

interface CommandOverviewPageProps {
  token: string;
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onNavigateTab: (tab: AdminTab) => void;
  onOpenFilteredQueue: (filter: { deptId?: string; search?: string }) => void;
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
  const autoRouted = queue.filter(isAutoRouted).length;

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        <div>
        <h1 className="page-title">
          {loading
            ? "Checking complaints"
            : waiting.length === 0
              ? "Nothing is waiting for you"
              : `${waiting.length} complaint${waiting.length === 1 ? "" : "s"} waiting for you`}
        </h1>
        <p className="mt-1 min-h-6 text-sm text-slate-600">
          {!loading && (
            <>
              {critical > 0 && <strong className="font-semibold text-rose-700">{critical} critical. </strong>}
              {disputed > 0 && <strong className="font-semibold text-amber-700">{disputed} reopened. </strong>}
              {autoRouted > 0 && `${autoRouted} sent to departments automatically.`}
            </>
          )}
        </p>
        </div>
        {waiting[0] && (
          <button type="button" className="btn btn-primary min-h-11 max-sm:w-full" onClick={() => onSelectTicket(waiting[0])}>
            Open the most urgent one
          </button>
        )}
      </header>

      {open.length > 0 && (
        <Road
          cases={open}
          nameOf={(g) => catMap.get(g.category_id)?.subcategory || g.category_id}
          onOpen={onSelectTicket}
          onMore={() => onNavigateTab("queue")}
        />
      )}

      <section className="panel @container overflow-hidden" aria-label="Most urgent complaints">
        {loading ? (
          <CaseRowsSkeleton />
        ) : waiting.length === 0 ? (
          <p className="px-6 py-10 text-sm text-slate-600">New complaints appear here on their own, most urgent first.</p>
        ) : (
          <div className="divide-y divide-slate-200">
            <CaseColumns />
            {waiting.slice(0, 6).map((g) => (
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
        <div className="border-t border-slate-200 px-4 py-2">
          <button type="button" className="btn btn-quiet" onClick={() => onNavigateTab("queue")}>
            See all {queue.length || ""} complaints
          </button>
        </div>
      </section>

      {analytics && (
        <DistrictCharts
          analytics={analytics}
          onOpenDepartment={(deptId) => onOpenFilteredQueue({ deptId })}
          onOpenTaluka={(taluka) => onOpenFilteredQueue({ search: taluka })}
        />
      )}
    </div>
  );
}
