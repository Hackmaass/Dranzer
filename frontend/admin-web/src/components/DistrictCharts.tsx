import { useState } from "react";
import type { CommandAnalytics } from "../lib/api";
import { Donut, Gauge } from "./Charts";
import { Segments } from "./Segments";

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

  const kept = summary.historical_total - summary.historical_breached;

  return (
    <section className="space-y-4" aria-labelledby="where-title">
      <header className="flex flex-wrap items-center justify-between gap-4 pt-4">
        <h2 id="where-title" className="section-title">
          Where complaints come from
        </h2>
        <Segments role="group" aria-label="Which complaints">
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
        </Segments>
      </header>

      {all === 0 ? (
        <p className="panel board-part text-sm text-slate-600">There are no complaints to count yet.</p>
      ) : (
        <>
          <div className="board-row board-row--share">
            {summary.historical_total > 0 && (
              <section className="deep board-part" aria-labelledby="kept-title">
                <h3 id="kept-title" className="text-lg font-bold">Promises kept in past cases</h3>
                <Gauge percent={Math.round((kept / summary.historical_total) * 100)} label="Deadlines kept" note={`${kept} of ${summary.historical_total}`} />
                <p className="mt-3 text-sm text-[#d8d5c6]">{summary.historical_breached} missed their day.</p>
                <button type="button" className="mt-1 min-h-10 text-sm font-semibold underline underline-offset-4" onClick={onSeeDelays}>
                  See which problems run late
                </button>
              </section>
            )}
            <section className="panel board-part" aria-labelledby="stand-title">
              <h3 id="stand-title" className="text-lg font-bold">How {all} complaints stand</h3>
              <Donut total={all} parts={[["Settled by officers", Math.max(0, all - open - byItself), "#1b7f45"], ["Handled automatically", byItself, "#22302a"], ["Still open", open, "#f0b429"]]} />
            </section>
          </div>
          <div className="board-row board-row--even">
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

/** The longest bar is the place with the most complaints. The red part of it was late or may be. */
function Ranked({ title, rows }: { title: string; rows: Array<{ key: string; name: string; n: number; late: number; open: () => void }> }) {
  const longest = Math.max(1, ...rows.map((row) => row.n));
  return (
    <section className="panel board-part" aria-label={title}>
      <h3 className="text-lg font-bold">{title}</h3>
      <p className="mt-1 flex flex-wrap gap-x-5 text-sm text-slate-600">
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-full bg-rose-600" aria-hidden="true" />Late or at risk</span>
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-full bg-brand-600" aria-hidden="true" />In time</span>
      </p>
      <ul className="mt-3">
        {rows.map(({ key, name, n, late, open }) => (
          <li key={key}>
            <button type="button" className="ranked" title={`${late} of ${n} late or at risk. Open the live ones.`} onClick={open}>
              <span className="truncate font-medium">{name}</span>
              <span className="ranked-way" aria-hidden="true">
                <span style={{ width: `${(n / longest) * 100}%` }}>
                  {late > 0 && <i className="bg-rose-600" style={{ flex: late }} />}
                  {n > late && <i className="bg-brand-600" style={{ flex: n - late }} />}
                </span>
              </span>
              <span className="text-right tabular-nums">
                <strong className="font-bold">{n}</strong>
                <span className="text-slate-600">, {late} late</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
