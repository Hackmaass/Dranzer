import { useCallback, useEffect, useState } from "react";
import type { Category } from "../lib/api";
import { extensions, type Lasting, type RepairSet } from "../lib/extensions";
import { formatDay } from "../lib/plainEnglish";
import { LoadFailed } from "./ui";

const date = (iso: string) => formatDay(iso, { year: "numeric" });

/** Of all repairs, how many were followed by a new report of the same damage. With the numbers behind every share. */
export function LastingRepairs({ token, categories }: { token: string; categories: Category[] }) {
  const [found, setFound] = useState<Lasting | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    try {
      setFound(await extensions.lasting(token));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);
  if (failed && !found) return <LoadFailed what="The repairs" onRetry={() => void load()} />;
  return (
    <section aria-labelledby="lasting-title" className="mb-12">
      <h2 id="lasting-title" className="section-title">Did the repair last?</h2>
      <p className="prose-line mt-1 text-slate-600">
        How often the same damage was reported again after a repair. Only repairs that were watched for the whole time count. Silence does not prove that a repair holds.
      </p>
      {!found ? (
        <div className="skeleton mt-4 h-40" role="status" aria-label="Looking at the repairs" />
      ) : (
        <div className="panel mt-4 divide-y divide-slate-200">
          <Repairs title="Real complaints, repair confirmed by the citizen" set={found.confirmed} categories={categories} />
          <Repairs title="Past complaints, made up for practice" set={found.practice} categories={categories} />
          <p className="px-6 py-4 text-slate-600 sm:px-8">
            As of {date(found.as_of)}. Left out: repairs that only the office reported ({found.unconfirmed.repairs.length}) and private complaints ({found.private_left_out}).
          </p>
        </div>
      )}
    </section>
  );
}

function Repairs({ title, set, categories }: { title: string; set: RepairSet; categories: Category[] }) {
  const back = set.repairs.filter((repair) => repair.came_back);
  return (
    <div className="px-6 py-6 sm:px-8">
      <h3 className="font-semibold">{title}</h3>
      <dl className="mt-3 grid gap-x-10 gap-y-5 sm:grid-cols-3">
        {set.windows.map((w) => (
          <div key={w.days} className="flex flex-col-reverse justify-end">
            <dt className="text-slate-600">within {w.days} days{w.too_early > 0 && `, ${w.too_early} too new to tell`}</dt>
            <dd>
              {w.repairs === 0 ? (
                <span className="font-semibold">Insufficient follow-up</span>
              ) : (
                <><span className="tall text-5xl leading-none tabular-nums">{w.came_back}</span> <span className="font-semibold">of {w.repairs} reported again</span></>
              )}
            </dd>
          </div>
        ))}
      </dl>
      {back.length > 0 && (
        <details className="mt-4">
          <summary className="cursor-pointer font-semibold underline underline-offset-4">Show the {back.length} that came back at any time</summary>
          <ul className="mt-3 max-h-80 divide-y divide-slate-200 overflow-y-auto">
            {back.map((r) => (
              <li key={r.reports[0].id} className="py-2">
                {categories.find((c) => c.category_id === r.category_id)?.subcategory ?? r.category_id}, {r.place}, {r.taluka}
                <span className="block text-slate-600">
                  Repaired {date(r.repaired)} ({r.reports.map((c) => c.id).join(", ")}), reported again {date(r.came_back!)} ({r.next_reports.map((c) => c.id).join(", ")})
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
