import { useState, type ReactNode } from "react";
import type { CommandAnalytics } from "../lib/api";
import { useDistrict } from "../lib/district";
import { KindIcon } from "./ui";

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
  const departments = most(analytics.departments, 8);
  const longest = Math.max(1, ...departments.map(total));

  return (
    <section className="panel space-y-8 p-5 sm:p-8" aria-labelledby="where-title">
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
          <div className="space-y-6">
            <Shares title={`How ${all} complaints stand`} total={all} parts={[["Settled by officers", Math.max(0, all - open - byItself), "#1650c8"], ["Handled automatically", byItself, "#0f9d7c"], ["Still open", open, "#d99a00"]]} />
            {summary.historical_total > 0 && (
              <Shares
                title={`Deadlines of the ${summary.historical_total} past ones`}
                total={summary.historical_total}
                parts={[["Kept", summary.historical_total - summary.historical_breached, "#1e7a46"], ["Missed", summary.historical_breached, "#b3201e"]]}
              >
                <button type="button" className="min-h-8 text-sm font-semibold underline underline-offset-4" onClick={onSeeDelays}>
                  See which problems run late
                </button>
              </Shares>
            )}
          </div>
          <div className="grid gap-x-12 gap-y-10 xl:grid-cols-2">
            <div>
              <h3 className="font-semibold">Departments with the most complaints</h3>
              <p className="mt-1 flex flex-wrap gap-x-5 text-sm text-slate-600">
                <span className="flex items-center gap-2">
                  <span className="size-3 bg-rose-600" aria-hidden="true" />
                  Late or at risk
                </span>
                <span className="flex items-center gap-2">
                  <span className="size-3 bg-brand-600" aria-hidden="true" />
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
                        className="group grid w-full grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 py-2 text-left text-sm"
                        title={`${late} of ${n} late or at risk. Open the live ones.`}
                        onClick={() => onOpenDepartment(d.department_id)}
                      >
                        <KindIcon department={d.department_id} className="row-span-2" />
                        <span className="font-medium group-hover:underline">{d.department_name}</span>
                        <span className="tabular-nums">
                          <strong className="font-semibold">{n}</strong>
                          <span className="text-slate-600">, {late} late</span>
                        </span>
                        <span className="col-span-2 mt-1 flex h-2.5 gap-0.5 transition-[width] duration-300 ease-(--ease-out)" style={{ width: `${(n / longest) * 100}%` }} aria-hidden="true">
                          {late > 0 && <span className="bg-rose-600" style={{ flex: late }} />}
                          {n > late && <span className="bg-brand-600" style={{ flex: n - late }} />}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
            <TalukaMap analytics={analytics} total={total} onOpen={onOpenTaluka} />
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
      <div className="mt-2 flex h-5 gap-0.5" aria-hidden="true">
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

/** What public/district.webp shows (citizen-app/scripts/landing/rooms.py). Another district gets the circles alone. */
const PICTURE = { of: "Nanded", west: 76.8282, east: 78.4718, south: 18.1598, north: 20.0302 };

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
  const district = useDistrict();
  const places = district?.talukas ?? [];
  const drawn = district?.name.en === PICTURE.of;
  if (places.length < 2) return null;
  const counts = new Map(analytics.talukas.map((t) => [t.taluka, total(t)]));
  const most = Math.max(1, ...counts.values());
  const [west, east] = [Math.min(...places.map((p) => p.lng)), Math.max(...places.map((p) => p.lng))];
  const [south, north] = [Math.min(...places.map((p) => p.lat)), Math.max(...places.map((p) => p.lat))];
  const spot = (p: { lat: number; lng: number }) =>
    drawn
      ? { left: `${((p.lng - PICTURE.west) / (PICTURE.east - PICTURE.west)) * 100}%`, top: `${((PICTURE.north - p.lat) / (PICTURE.north - PICTURE.south)) * 100}%` }
      : { left: `${8 + ((p.lng - west) / (east - west)) * 84}%`, top: `${6 + ((north - p.lat) / (north - south)) * 86}%` };
  return (
    <div>
      <h3 className="font-semibold">Talukas, where they lie in the district</h3>
      <p className="mt-1 text-sm text-slate-600">A bigger circle is more complaints. Choose one to see the live ones.</p>
      <div className={drawn ? "relative mx-auto mt-4 aspect-[1000/1203] w-full max-w-[34rem] bg-[url(/district.webp)] bg-contain" : "relative mt-3 h-[29rem]"}>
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
              className={`group absolute flex -translate-x-1/2 -translate-y-1/2 items-center text-sm font-semibold leading-5 [text-shadow:0_0_3px_#fff,0_0_3px_#fff,0_0_6px_#fff] ${crowded ? "flex-col-reverse" : "flex-col"}`}
              style={spot(p)}
              onClick={() => onOpen(p.name)}
            >
              <span
                className={`grid place-items-center rounded-full text-xs font-bold tabular-nums ring-2 ring-white [text-shadow:none] ${n ? "bg-brand-600 text-white group-hover:bg-brand-800" : "border border-slate-400 bg-white text-slate-600"}`}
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
