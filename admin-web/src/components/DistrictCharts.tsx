import { useState } from "react";
import type { CommandAnalytics } from "../lib/api";
import { useDistrict } from "../lib/district";

type Scope = "all" | "live" | "past";
type Counted = { live_total: number; historical_total: number; historical_breached: number };

/** Where complaints come from: which department and which taluka. Which problems run late stands on "Delays". */
export function DistrictCharts({
  analytics,
  onOpenDepartment,
  onOpenTaluka,
}: {
  analytics: CommandAnalytics;
  onOpenDepartment: (departmentId: string) => void;
  onOpenTaluka: (taluka: string) => void;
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
  const departments = most(analytics.departments, 8);
  const longest = Math.max(1, ...departments.map(total));

  return (
    <section className="space-y-10 border-t border-slate-300 pt-8" aria-labelledby="where-title">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="where-title" className="section-title">
            Where complaints come from
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            {Math.max(0, all - open - byItself)} settled by officers, {byItself} handled automatically, {open} still open.
          </p>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Which complaints">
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
          <div className="grid gap-x-12 gap-y-10 xl:grid-cols-2">
            <div>
              <h3 className="font-semibold">Departments with the most complaints</h3>
              <p className="mt-1 flex flex-wrap gap-x-5 text-sm text-slate-600">
                <span className="flex items-center gap-2">
                  <span className="size-3 rounded-sm bg-rose-600" aria-hidden="true" />
                  Late or at risk
                </span>
                <span className="flex items-center gap-2">
                  <span className="size-3 rounded-sm bg-brand-400" aria-hidden="true" />
                  In time
                </span>
              </p>
              <ul className="mt-3">
                {departments.map((d) => {
                  const n = total(d);
                  const late = Math.min(n, pick(d.live_sla_risk, d.historical_breached));
                  return (
                    <li key={d.department_id}>
                      <button
                        type="button"
                        className="group grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-3 py-1.5 text-left text-sm"
                        title={`${late} of ${n} late or at risk. Open the live ones.`}
                        onClick={() => onOpenDepartment(d.department_id)}
                      >
                        <span className="group-hover:underline">{d.department_name}</span>
                        <span className="tabular-nums">
                          <strong className="font-semibold">{n}</strong>
                          <span className="text-slate-600">, {late} late</span>
                        </span>
                        <span className="col-span-2 mt-1 flex h-2.5 gap-0.5 transition-[width] duration-300 ease-(--ease-out)" style={{ width: `${(n / longest) * 100}%` }} aria-hidden="true">
                          {late > 0 && <span className="rounded-r-xs bg-rose-600" style={{ flex: late }} />}
                          {n > late && <span className="rounded-r bg-brand-400" style={{ flex: n - late }} />}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
            <TalukaMap analytics={analytics} total={total} onOpen={onOpenTaluka} />
          </div>
      )}
    </section>
  );
}

/** The talukas where they lie in the district. A bigger circle is more complaints. */
function TalukaMap({
  analytics,
  total,
  onOpen,
}: {
  analytics: CommandAnalytics;
  total: (row: Counted) => number;
  onOpen: (taluka: string) => void;
}) {
  const places = useDistrict()?.talukas ?? [];
  if (places.length < 2) return null;
  const counts = new Map(analytics.talukas.map((t) => [t.taluka, total(t)]));
  const most = Math.max(1, ...counts.values());
  const [west, east] = [Math.min(...places.map((p) => p.lng)), Math.max(...places.map((p) => p.lng))];
  const [south, north] = [Math.min(...places.map((p) => p.lat)), Math.max(...places.map((p) => p.lat))];
  return (
    <div>
      <h3 className="font-semibold">Talukas, where they lie in the district</h3>
      <p className="mt-1 text-sm text-slate-600">A bigger circle is more complaints. Choose one to see the live ones.</p>
      <div className="relative mt-3 h-[29rem]">
        {places.map((p) => {
          const n = counts.get(p.name) ?? 0;
          const size = 24 + 12 * Math.sqrt(n / most);
          // The name goes above the circle when a neighbour lies just below it.
          const crowded = places.some((o) => {
            const down = (p.lat - o.lat) / (north - south);
            return down > 0 && down < 0.14 && Math.abs(o.lng - p.lng) / (east - west) < 0.15;
          });
          return (
            <button
              key={p.name}
              type="button"
              className={`group absolute flex -translate-x-1/2 -translate-y-1/2 items-center text-sm leading-5 ${crowded ? "flex-col-reverse" : "flex-col"}`}
              style={{ left: `${8 + ((p.lng - west) / (east - west)) * 84}%`, top: `${6 + ((north - p.lat) / (north - south)) * 86}%` }}
              onClick={() => onOpen(p.name)}
            >
              <span
                className={`grid place-items-center rounded-full ring-2 ring-slate-50 text-xs font-semibold tabular-nums ${n ? "bg-brand-600 text-white group-hover:bg-brand-800" : "border border-slate-400 bg-white text-slate-600"}`}
                style={{ width: size, height: size }}
              >
                {n}
              </span>
              <span className="group-hover:underline">{p.name}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
