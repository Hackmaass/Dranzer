import { useCallback, useEffect, useMemo, useState } from "react";
import { CaseColumns, CaseRow, LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Category, type Department, type Grievance, type NotificationOutboxItem, type SupervisorAlert, type WorkOrder } from "../lib/api";
import { formatDelivery, isLate } from "../lib/plainEnglish";

interface SlaAlertsPageProps {
  token: string;
  categories: Category[];
  departments: Department[];
  liveVersion?: number;
  isSupervisor: boolean;
  onOpenCaseId: (id: string) => void;
  notify: (text: string, undo?: () => void) => void;
  onRefreshParent?: () => void;
  onSelectTicket: (ticket: Grievance) => void;
}

interface DelayData {
  alerts: Grievance[];
  stats: Awaited<ReturnType<typeof api.getSlaAlerts>>["historical_category_stats"];
  workOrders: WorkOrder[];
  messages: NotificationOutboxItem[];
  /** Null when the list did not load: an alert must never look as if it were not there. */
  supervisor: SupervisorAlert[] | null;
}

export function SlaAlertsPage({
  token,
  categories,
  departments,
  liveVersion = 0,
  isSupervisor,
  onOpenCaseId,
  notify,
  onRefreshParent,
  onSelectTicket,
}: SlaAlertsPageProps) {
  const [data, setData] = useState<DelayData | null>(null);
  const [failed, setFailed] = useState(false);
  const [checking, setChecking] = useState(false);

  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);

  const load = useCallback(async () => {
    try {
      const [sla, workOrders, messages, supervisor] = await Promise.all([
        api.getSlaAlerts(token),
        api.getWorkOrders(token),
        api.getNotifications(token),
        isSupervisor ? api.getSupervisorAlerts(token).catch(() => null) : [], // A department desk has no such list.
      ]);
      setData({ alerts: sla.alerts.filter(isLate), stats: sla.historical_category_stats, workOrders, messages, supervisor });
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token, isSupervisor]);

  useEffect(() => {
    void load();
  }, [load, liveVersion]);

  const checkNow = async () => {
    setChecking(true);
    try {
      const res = await api.runSlaSweep(token);
      notify(`${res.checked_count} open complaints checked. ${res.escalated_count} newly flagged.`);
      await load();
      onRefreshParent?.();
    } catch (err) {
      notify(err instanceof Error ? err.message : "The check failed. Please try again.");
    } finally {
      setChecking(false);
    }
  };

  const act = async (work: () => Promise<string>) => {
    try {
      notify(await work());
    } catch (err) {
      notify(err instanceof Error ? err.message : "That did not work. Please try again.");
    }
    await load();
  };

  if (!data && !failed) return <PageSkeleton />;
  if (!data) return <LoadFailed title="Delays" what="The delays" onRetry={() => void load()} />;

  const slowest = Object.entries(data.stats)
    .sort((a, b) => b[1].breach_rate - a[1].breach_rate)
    .slice(0, 6);

  return (
    <div className="space-y-8">
      <header className="room flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Delays</h1>
          <p className="prose-line mt-1 text-sm text-slate-600">
            Complaints that are late or likely to be late, judged from how long similar past cases took.
          </p>
        </div>
        <button type="button" className="btn" disabled={checking} onClick={() => void checkNow()}>
          {checking ? "Checking…" : "Check deadlines now"}
        </button>
      </header>

      {data.supervisor === null && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-4 rounded-lg bg-amber-50 px-6 py-4 text-sm text-amber-900">
          <span>Alerts for the supervisor could not be loaded.</span>
          <button type="button" className="btn" onClick={() => void load()}>
            Try again
          </button>
        </div>
      )}

      {data.supervisor && data.supervisor.length > 0 && (
        <section>
          <h2 className="section-title">Waiting for the supervisor ({data.supervisor.length})</h2>
          <ul className="panel mt-4 max-h-96 divide-y divide-slate-200 overflow-y-auto">
            {data.supervisor.map((a) => (
              <li key={a.alert_id} className="flex items-center justify-between gap-4 px-6 py-3 text-sm">
                <span>
                  <button
                    type="button"
                    className="record-link"
                    onClick={() => onOpenCaseId(a.grievance_id)}
                  >
                    {a.grievance_id}
                  </button>{" "}
                  {a.level === "BREACHED" ? "is past its deadline" : "is close to its deadline or was reopened"}
                </span>
                <button
                  type="button"
                  className="btn"
                  aria-label={`Mark the alert for ${a.grievance_id} as seen`}
                  onClick={() => void act(() => api.acknowledgeAlert(token, a.alert_id).then(() => "Marked as seen."))}
                >
                  Seen
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.alerts.length === 0 ? (
        <div className="panel p-6">
          <p className="font-semibold">Nothing is running late</p>
          <p className="mt-1 text-sm text-slate-600">Deadlines are checked automatically in the background.</p>
        </div>
      ) : (
        <div className="panel @container divide-y divide-slate-200 overflow-hidden">
          <CaseColumns />
          {data.alerts.map((g) => (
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

      <section>
        <h2 className="section-title">Problems that often run late</h2>
        <p className="mt-1 text-sm text-slate-600">How many past complaints ended after the deadline, and how long they took.</p>
        <ul className="panel mt-4 divide-y divide-slate-200">
          {slowest.map(([id, s]) => (
            <li key={id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-2 px-6 py-3 text-sm sm:grid-cols-[minmax(0,1fr)_12rem_4rem]">
              <span>
                <span className="block font-medium">{catMap.get(id)?.subcategory || id}</span>
                <span className="block text-xs text-slate-600">
                  {s.avg_resolution_days} days on average{catMap.get(id) && `, the limit is ${catMap.get(id)!.sla_days}`}
                </span>
              </span>
              <span className="order-last col-span-2 h-2 rounded bg-slate-100 sm:order-none sm:col-span-1" aria-hidden="true">
                <span
                  className="block h-2 rounded bg-brand-500"
                  style={{ width: `${Math.round(s.breach_rate * 100)}%` }}
                />
              </span>
              <span className="text-right font-semibold tabular-nums">{Math.round(s.breach_rate * 100)}%</span>
            </li>
          ))}
        </ul>
      </section>

      <div className="space-y-4">
        <details className="disclosure panel">
          <summary>Work orders to departments ({data.workOrders.length})</summary>
          <Records
            empty="No work orders yet. One is created when work starts on a complaint."
            rows={data.workOrders.map((w) => ({
              key: String(w.work_order_id),
              title: deptMap.get(w.department_id)?.department_name || w.department_id,
              detail: w.grievance_id,
              state: formatDelivery(w.dispatch_status),
              retry:
                w.dispatch_status === "FAILED"
                  ? () => void act(async () => {
                      const { dispatch_status } = await api.retryWorkOrder(token, String(w.work_order_id));
                      return dispatch_status === "DELIVERED" ? "Work order delivered." : "It could not be delivered. Try again later.";
                    })
                  : undefined,
            }))}
          />
        </details>
        <details className="disclosure panel">
          <summary>Messages to citizens ({data.messages.length})</summary>
          <Records
            empty="No messages yet."
            rows={data.messages.map((n) => ({
              key: String(n.id),
              title: n.message_body,
              detail: `${n.grievance_id}, ${n.recipient_masked}`,
              state: formatDelivery(n.status),
              retry: n.status.startsWith("LIVE_FALLBACK_4")
                ? () => void act(async () => `Message: ${formatDelivery((await api.retryMessage(token, String(n.id))).status).toLowerCase()}.`)
                : undefined,
            }))}
          />
        </details>
      </div>
    </div>
  );
}

function Records({
  rows,
  empty,
}: {
  rows: Array<{ key: string; title: string; detail: string; state: string; retry?: () => void }>;
  empty: string;
}) {
  if (rows.length === 0) return <p className="border-t border-slate-200 px-6 py-4 text-sm text-slate-600">{empty}</p>;
  return (
    <ul className="max-h-80 divide-y divide-slate-200 overflow-y-auto border-t border-slate-200">
      {rows.map((row) => (
        <li key={row.key} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2 px-6 py-3 text-sm sm:flex-nowrap">
          <span className="min-w-0">
            <span className="prose-line block">{row.title}</span>
            <span className="block text-xs text-slate-600">{row.detail}</span>
          </span>
          <span className="shrink-0 text-right text-slate-700">
            {row.state}
            {row.retry && (
              <button type="button" className="btn ml-3" onClick={row.retry}>
                Try again
              </button>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
