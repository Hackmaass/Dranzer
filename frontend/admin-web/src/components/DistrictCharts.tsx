import { useState, type ReactNode } from "react";
import type { CommandAnalytics } from "../lib/api";

type Scope = "all" | "live" | "past";
type Counted = { live_total: number; historical_total: number; historical_breached: number };

/** Where complaints come from: which department and which taluka. Which problems run late stands on "Delays". */
export function DistrictCharts({
  analytics,
  onOpenDepartment,
  onOpenTaluka,
  onSeeDelays,
}: {
  analytics: CommandAnalytics;
  onOpenDepartment: (departmentId: string) => void;
  onOpenTaluka: (taluka: string) => void;
  onSeeDelays: () => void;
}) {
  const [scope, setScope] = useState<Scope>("all");
  const { summary, auto_closed_brief: auto } = analytics;
  const pick = (live: number, past: number) => (scope === "live" ? live : scope === "past" ? past : live + past);
  const total = (row: Counted) => pick(row.live_total, row.historical_total);
  const most = <T extends Counted>(rows: T[], n: number) =>
    rows.filter((row) => total(row) > 0).sort((a, b) => total(b) - total(a)).slice(0, n);

  const all = pick(summary.live_total, summary.historical_total);
  const open = pick(summary.live_open, summary.historical_open);
  const byItself = pick(auto.live_count, auto.historical_count);
  const split = (row: Counted & { live_sla_risk: number }) => ({ n: total(row), late: Math.min(total(row), pick(row.live_sla_risk, row.historical_breached)) });

  return (
    <section className="space-y-8" aria-labelledby="where-title">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="where-title" className="section-title">
            Where complaints come from
          </h2>
        </div>
        <div className="segments" role="group" aria-label="Which complaints">
          {(
            [
              ["all", "Both", summary.live_total + summary.historical_total],
              ["live", "Live", summary.live_total],
              ["past", "Past records", summary.historical_total],
            ] as const
          ).map(([id, label, n]) => (
            <button key={id} type="button" className="choice" aria-pressed={scope === id} onClick={() => setScope(id)}>
              {label} <span>{n}</span>
            </button>
          ))}
        </div>
      </header>

      {all === 0 ? (
        <p className="text-sm text-slate-600">There are no complaints to count yet.</p>
      ) : (
        <>
          <div className="grid gap-x-14 gap-y-6 lg:grid-cols-2">
            <Shares title={`How ${all} complaints stand`} total={all} parts={[["Settled by officers", Math.max(0, all - open - byItself), "#0f6247"], ["Handled automatically", byItself, "#7fb79b"], ["Still open", open, "#d99a00"]]} />
            {summary.historical_total > 0 && (
              <Shares
                title={`Deadlines of the ${summary.historical_total} past ones`}
                total={summary.historical_total}
                parts={[["Kept", summary.historical_total - summary.historical_breached, "#2a8038"], ["Missed", summary.historical_breached, "#b3201e"]]}
              >
                <button type="button" className="min-h-8 text-sm font-semibold underline underline-offset-4" onClick={onSeeDelays}>
                  See which problems run late
                </button>
              </Shares>
            )}
          </div>
          <p className="flex flex-wrap gap-x-5 text-sm text-slate-600">
            <span className="flex items-center gap-2">
              <span className="size-3 bg-rose-600" aria-hidden="true" />
              Late or at risk
            </span>
            <span className="flex items-center gap-2">
              <span className="size-3 bg-brand-600" aria-hidden="true" />
              In time
            </span>
          </p>
          <div className="!mt-5 grid gap-x-14 gap-y-10 lg:grid-cols-2">
            <Ranked
              title="Departments with the most complaints"
              rows={most(analytics.departments, 8).map((d) => ({ key: d.department_id, name: d.department_name, ...split(d), open: () => onOpenDepartment(d.department_id) }))}
            />
            <Ranked
              title="Talukas with the most complaints"
              rows={most(analytics.talukas, 8).map((d) => ({ key: d.taluka, name: d.taluka, ...split(d), open: () => onOpenTaluka(d.taluka) }))}
            />
          </div>
        </>
      )}
    </section>
  );
}

/** All of something as one line. Every part has its name and number below it. */
function Shares({ title, total, parts, children }: { title: string; total: number; parts: Array<[name: string, n: number, paint: string]>; children?: ReactNode }) {
  const shown = parts.filter(([, n]) => n > 0);
  // The last part gets what is left, so that the parts are always 100 together.
  const percents = shown.map(([, n]) => Math.round((n / total) * 100));
  percents[percents.length - 1] = 100 - percents.slice(0, -1).reduce((sum, n) => sum + n, 0);
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-6">
        <h3 className="font-semibold">{title}</h3>
        {children}
      </div>
      <div className="mt-2 flex h-6 gap-0.5 overflow-hidden rounded-sm" aria-hidden="true">
        {shown.map(([name, n, paint]) => (
          <span key={name} className="min-w-1" style={{ flex: n, background: paint }} />
        ))}
      </div>
      <dl className="mt-2 flex flex-wrap gap-x-8 gap-y-1 text-sm">
        {shown.map(([name, n, paint], i) => (
          <div key={name} className="flex items-center gap-2">
            <span className="size-3" style={{ background: paint }} aria-hidden="true" />
            <dt>{name}</dt>
            <dd className="tabular-nums">
              <strong className="font-bold">{n}</strong> <span className="text-slate-600">{percents[i]}%</span>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** The longest bar is the place with the most complaints. The red part of it was late or may be. */
function Ranked({ title, rows }: { title: string; rows: Array<{ key: string; name: string; n: number; late: number; open: () => void }> }) {
  const longest = Math.max(1, ...rows.map((row) => row.n));
  return (
    <div>
      <h3 className="font-semibold">{title}</h3>
      <ul className="mt-2">
        {rows.map(({ key, name, n, late, open }) => (
          <li key={key}>
            <button
              type="button"
              className="group grid min-h-10 w-full grid-cols-[minmax(0,11rem)_minmax(0,1fr)_5.5rem] items-center gap-x-4 text-left text-sm max-sm:grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_5rem]"
              title={`${late} of ${n} late or at risk. Open the live ones.`}
              onClick={open}
            >
              <span className="truncate font-medium group-hover:underline">{name}</span>
              <span className="flex h-3 gap-0.5 transition-[width] duration-300 ease-(--ease-out)" style={{ width: `${(n / longest) * 100}%` }} aria-hidden="true">
                {late > 0 && <span className="bg-rose-600" style={{ flex: late }} />}
                {n > late && <span className="bg-brand-600" style={{ flex: n - late }} />}
              </span>
              <span className="text-right tabular-nums">
                <strong className="font-semibold">{n}</strong>
                <span className="text-slate-600">, {late} late</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
