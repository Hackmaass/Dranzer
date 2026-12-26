import { useEffect, useMemo, useState } from "react";
import { AnalyticsInfographics } from "../components/AnalyticsInfographics";
import type { AdminTab } from "../components/Layout";
import { CaseRow, CaseRowsSkeleton } from "../components/ui";
import { api, type Category, type CommandAnalytics, type Department, type Grievance } from "../lib/api";
import { buildTeamDirectory, isAutoRouted, needsOfficerDecision } from "../lib/plainEnglish";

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

type AnalyticsScope = "combined" | "live" | "historical";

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
  const [scope, setScope] = useState<AnalyticsScope>("combined");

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

  const teamLoad = useMemo(
    () =>
      buildTeamDirectory(departments, categories, queue)
        .filter((t) => t.openTickets.length > 0)
        .sort((a, b) => b.openTickets.length - a.openTickets.length)
        .slice(0, 5),
    [departments, categories, queue]
  );

  const autoRouted = queue.filter(isAutoRouted).length;

  return (
    <div className="space-y-8">
      <header>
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
      </header>

      <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_18rem]">
        <section className="panel overflow-hidden" aria-label="Most urgent complaints">
          {loading ? (
            <CaseRowsSkeleton />
          ) : waiting.length === 0 ? (
            <p className="px-6 py-10 text-sm text-slate-600">
              New complaints appear here on their own, most urgent first.
            </p>
          ) : (
            <div className="divide-y divide-slate-200">
              {waiting.slice(0, 6).map((g) => (
                <CaseRow
                  key={g.grievance_id}
                  ticket={g}
                  category={catMap.get(g.category_id)}
                  department={deptMap.get(g.department_id)}
                  hideStatus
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

        <aside aria-labelledby="team-load">
          <h2 id="team-load" className="text-base font-semibold">
            Open cases by department
          </h2>
          {teamLoad.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600">No open cases.</p>
          ) : (
            <ul className="mt-2 divide-y divide-slate-200">
              {teamLoad.map((t) => (
                <li key={t.department.department_id}>
                  <button
                    type="button"
                    className="flex min-h-11 w-full items-center justify-between gap-4 py-2 text-left text-sm hover:text-brand-600"
                    onClick={() => onOpenFilteredQueue({ deptId: t.department.department_id })}
                  >
                    <span>{t.department.department_name}</span>
                    <span className="font-semibold tabular-nums">{t.openTickets.length}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>

      {/* District Analysis Infographics & Focus Centre */}
      {analytics && (
        <section className="district-panel p-5 sm:p-7 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-brand-100 pb-3.5">
            <div>
              <h2 className="section-title">Where complaints come from</h2>
              <p className="mt-1 text-sm text-slate-600">
                Live complaints and {analytics.summary.historical_total} past records
              </p>
            </div>

            <div className="flex flex-wrap rounded-lg border border-brand-200 bg-brand-50/60 p-1 text-xs">
              {(
                [
                  { id: "combined", label: `Combined (Live + ${analytics.summary.historical_total} Past)` },
                  { id: "live", label: `Live Active (${analytics.summary.live_total})` },
                  { id: "historical", label: `Past Dataset (${analytics.summary.historical_total})` },
                ] as Array<{ id: AnalyticsScope; label: string }>
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setScope(opt.id)}
                  aria-pressed={scope === opt.id}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition-colors ${
                    scope === opt.id
                      ? "bg-brand-600 text-white"
                      : "text-brand-900 hover:bg-brand-100"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Interactive SVG Infographics */}
          <AnalyticsInfographics
            analytics={analytics}
            scope={scope}
            onOpenDepartment={(deptId) => onOpenFilteredQueue({ deptId })}
            onOpenTaluka={(taluka) => onOpenFilteredQueue({ search: taluka })}
          />
        </section>
      )}

    </div>
  );
}
