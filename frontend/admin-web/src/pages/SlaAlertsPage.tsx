import { useCallback, useEffect, useMemo, useState } from "react";
import { remindersSent, waitsFor } from "../components/CaseExtensions";
import { CaseTasks } from "../components/CaseTasks";
import { CaseColumns, CaseRow, Disclosure, LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Category, type Department, type Grievance, type NotificationOutboxItem, type Officer, type SupervisorAlert, type WorkOrder } from "../lib/api";
import { extensions, taskWord, type Escalated, type OpenTask, type SilentCitizens } from "../lib/extensions";
import { formatDay, formatDelivery, formatTime, isLate } from "../lib/plainEnglish";

interface SlaAlertsPageProps {
  token: string;
  categories: Category[];
  departments: Department[];
  liveVersion?: number;
  officer: Officer;
  onOpenCaseId: (id: string) => void;
  notify: (text: string, undo?: () => void) => void;
  onRefreshParent?: () => void;
  onSelectTicket: (ticket: Grievance) => void;
  /** One department and its complaints. Without it: the whole district. */
  only?: { department: string; ids: Set<string> };
}

interface DelayData {
  alerts: Grievance[];
  stats: Awaited<ReturnType<typeof api.getSlaAlerts>>["historical_category_stats"];
  workOrders: WorkOrder[];
  messages: NotificationOutboxItem[];
  /** Null when the list did not load: an alert must never look as if it were not there. */
  supervisor: SupervisorAlert[] | null;
  escalated: Escalated[] | null;
  silent: SilentCitizens | null;
  tasks: OpenTask[] | null;
}

/** The same lists for one department. A task belongs to the office that does it, whoever has the complaint. */
function onlyOf(all: DelayData, department: string, ids: Set<string>): DelayData {
  const mine = (row: { grievance_id: string }) => ids.has(row.grievance_id);
  const items = all.silent?.items.filter(mine) ?? [];
  return {
    ...all,
    alerts: all.alerts.filter(mine),
    workOrders: all.workOrders.filter((order) => order.department_id === department),
    messages: all.messages.filter(mine),
    supervisor: all.supervisor?.filter(mine) ?? null,
    escalated: all.escalated?.filter(mine) ?? null,
    silent: all.silent && { items, summary: { ...all.silent.summary, urgent_unfinished_count: 0 } },
    tasks: all.tasks?.filter((task) => task.department_id === department) ?? null,
  };
}

export function SlaAlertsPage({
  token,
  categories,
  departments,
  liveVersion = 0,
  officer,
  onOpenCaseId,
  notify,
  onRefreshParent,
  onSelectTicket,
  only,
}: SlaAlertsPageProps) {
  const isSupervisor = officer.may.includes("supervise");
  const [everything, setData] = useState<DelayData | null>(null);
  const data = useMemo(() => (everything && only ? onlyOf(everything, only.department, only.ids) : everything), [everything, only]);
  const [failed, setFailed] = useState(false);
  const [checking, setChecking] = useState(false);

  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);

  const load = useCallback(async () => {
    try {
      const [sla, workOrders, messages, supervisor, escalated, silent, tasks] = await Promise.all([
        api.getSlaAlerts(token),
        api.getWorkOrders(token),
        api.getNotifications(token),
        isSupervisor ? api.getSupervisorAlerts(token).catch(() => null) : [], // A department desk has no such list.
        extensions.escalated(token).catch(() => null),
        extensions.silent(token).catch(() => null),
        extensions.openTasks(token).catch(() => null),
      ]);
      setData({ alerts: sla.alerts.filter(isLate), stats: sla.historical_category_stats, workOrders, messages, supervisor, escalated, silent, tasks });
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

  // "#/sla/GRV-2026-0001" opens the tasks of this case at once.
  const wanted = window.location.hash.split("/")[2];
  const showWanted = useCallback((row: HTMLLIElement | null) => row?.scrollIntoView({ block: "center" }), []);

  if (!data && !failed) return <PageSkeleton />;
  if (!data) return <LoadFailed title="Delays" what="The delays" onRetry={() => void load()} />;

  const unfinished = data.silent?.summary.urgent_unfinished_count ?? 0;
  const taskCases = [...new Set(data.tasks?.map((task) => task.grievance_id))];
  const link = (id: string) => (
    <button type="button" className="record-link" onClick={() => onOpenCaseId(id)}>
      {id}
    </button>
  );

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

      {[data.supervisor, data.escalated, data.silent, data.tasks].includes(null) && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-4 rounded-lg bg-amber-50 px-6 py-4 text-sm text-amber-900">
          <span>A part of this page could not be loaded, so something may be missing here.</span>
          <button type="button" className="btn" onClick={() => void load()}>
            Try again
          </button>
        </div>
      )}

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_23rem]">
      <div className="min-w-0 space-y-4">
      {data.alerts.length === 0 ? (
        <div className="panel p-6">
          <p className="font-semibold">Nothing is running late</p>
          <p className="mt-1 text-sm text-slate-600">Deadlines are checked automatically in the background.</p>
        </div>
      ) : (
        <div className="rows @container divide-y divide-slate-200">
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

      <section className="panel divide-y divide-slate-200 empty:hidden" aria-label="What else waits">
        {!!data.tasks?.length && (
          <Disclosure id="open-tasks" open={!isSupervisor && taskCases.length > 0} title="Tasks shared between offices" note={`${data.tasks.length} open`}>
            {taskCases.length === 0 && <p>No open task.</p>}
            <ul className="divide-y divide-slate-200">
              {taskCases.map((id) => {
                const mine = data.tasks!.filter((task) => task.grievance_id === id);
                return (
                  <li key={id} className="py-3 first:pt-0" ref={id === wanted ? showWanted : undefined}>
                    <details open={id === wanted || undefined}>
                      <summary className="flex min-h-11 cursor-pointer flex-wrap items-center gap-x-4">
                        <span className="font-semibold underline underline-offset-4">{id}</span>
                        <span>{mine.map((task) => `${task.title ?? "Protected task"} (${task.late ? "late" : taskWord[task.status].toLowerCase()}, due ${formatDay(task.due_at)})`).join("; ")}</span>
                      </summary>
                      <div className="pt-3">
                        <CaseTasks token={token} grievanceId={id} officer={officer} departments={departments} hideIdentity={mine[0].protected} notify={notify} />
                      </div>
                    </details>
                  </li>
                );
              })}
            </ul>
          </Disclosure>
        )}
        {!!data.escalated?.length && (
          <Disclosure id="escalated" title="Passed up to a higher officer" note={String(data.escalated.length)}>
            {data.escalated.length === 0 && <p>No complaint had to be passed up.</p>}
            <ul className="max-h-96 divide-y divide-slate-200 overflow-y-auto">
              {data.escalated.map((row) => (
                <li key={row.grievance_id} className="py-2">
                  {link(row.grievance_id)} is with the {row.owner.title}, due {formatTime(row.due_at)}.
                  {row.needs_person && <strong className="font-semibold"> A person has to step in.</strong>}
                </li>
              ))}
            </ul>
          </Disclosure>
        )}
        {data.silent && data.silent.items.length + unfinished > 0 && (
          <Disclosure id="silent" open={unfinished > 0} title="Citizens who have not answered" note={String(data.silent.items.length)}>
            <p className="prose-line mb-3">The app reminds them after 24 and 72 hours. No complaint is closed because nobody answered.</p>
            {unfinished > 0 && (
              <p className="mb-3 rounded-lg bg-amber-50 p-4 text-amber-900">
                {unfinished === 1 ? "One person has" : `${unfinished} people have`} begun an urgent report and not sent it. For their privacy nobody can read it here.
              </p>
            )}
            <ul className="max-h-96 divide-y divide-slate-200 overflow-y-auto">
              {data.silent.items.map((row) => (
                <li key={`${row.grievance_id}-${row.question}`} className="py-2">
                  {link(row.grievance_id)}: {waitsFor(row.question)} Asked {formatTime(row.waiting_since)}, {remindersSent(row.reminders.length)}.
                  {row.escalated_for_person && <strong className="font-semibold"> A person should call.</strong>}
                </li>
              ))}
            </ul>
          </Disclosure>
        )}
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
      <aside className="min-w-0 space-y-4">
      {data.supervisor && data.supervisor.length > 0 && (
        <section className="panel board-part">
          <h2 className="section-title">Waiting for the supervisor ({data.supervisor.length})</h2>
          <ul className="mt-3 max-h-96 divide-y divide-slate-200 overflow-y-auto">
            {data.supervisor.map((a) => (
              <li key={a.alert_id} className="flex items-center justify-between gap-4 py-3 text-sm">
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

      <section className="panel board-part">
        <h2 className="section-title">Problems that often run late</h2>
        <p className="mt-1 text-sm text-slate-600">How many past complaints ended after the deadline, and how long they took.</p>
        <ul className="mt-3 divide-y divide-slate-200">
          {slowest.map(([id, s]) => (
            <li key={id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-2 py-3 text-sm">
              <span>
                <span className="block font-medium">{catMap.get(id)?.subcategory || id}</span>
                <span className="block text-xs text-slate-600">
                  {s.avg_resolution_days} days on average{catMap.get(id) && `, the limit is ${catMap.get(id)!.sla_days}`}
                </span>
              </span>
              <span className="order-last col-span-2 h-2 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
                <span
                  className="block h-2 rounded-full bg-rose-600"
                  style={{ width: `${Math.round(s.breach_rate * 100)}%` }}
                />
              </span>
              <span className="text-right font-semibold tabular-nums">{Math.round(s.breach_rate * 100)}%</span>
            </li>
          ))}
        </ul>
      </section>

      </aside>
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
