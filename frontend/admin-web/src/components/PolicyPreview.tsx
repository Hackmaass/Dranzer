import { useEffect, useRef, useState } from "react";
import type { Category } from "../lib/api";
import type { PolicyPreview as Preview, PreviewRow } from "../lib/extensions";
import { formatDay, formatTime } from "../lib/plainEnglish";

const many = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
const day = (iso: string) => formatDay(iso, { year: "numeric" });

/** What the new rules would do to the open complaints, before anybody approves them. Nothing is saved until "Approve". */
export function PolicyPreview({ preview, categories, busy, onApprove, onCancel, onMore }: {
  preview: Preview;
  categories: Category[];
  busy: boolean;
  onApprove: () => void;
  onCancel: () => void;
  onMore: () => Promise<void>;
}) {
  const title = useRef<HTMLHeadingElement>(null);
  const [loading, setLoading] = useState(false);
  useEffect(() => title.current?.focus(), [preview.plan]);
  const { counts } = preview;
  // The same complaint can be in more than one line, so the lines are never added up.
  const lines = [
    [counts.moves, "go to another office"],
    [counts.shorter, "get less time"],
    [counts.longer, "get more time"],
    [counts.new_questions, "bring a new question to the citizen"],
    [counts.review, "go back to an officer first"],
    [counts.protected, "become private"],
    [counts.kept_by_officer, "stay where an officer put them, although the rules name another office"],
    [counts.withdrawn, "keep their old rules, because their type is not in the new ones"],
  ].filter(([n]) => n) as Array<[number, string]>;

  return (
    <section className="panel overflow-hidden" aria-labelledby="preview-title">
      <div className="p-6 sm:p-8">
        <h2 id="preview-title" ref={title} tabIndex={-1} className="section-title outline-none">
          If you approve {preview.version} now
        </h2>
        <p className="mt-1 text-slate-600">
          {many(preview.checked, "open complaint", "open complaints")} compared at {formatTime(preview.as_of)}. {preview.active} still counts, and nothing has been changed.
        </p>

        {preview.affected === 0 ? (
          <p className="mt-6 text-lg font-semibold">No open complaint would change.</p>
        ) : (
          <div className="mt-6 grid gap-x-10 gap-y-6 md:grid-cols-[auto_minmax(0,1fr)]">
            <p className={counts.newly_overdue ? "text-rose-700" : ""}>
              <span className="tall block text-7xl leading-none tabular-nums">{counts.newly_overdue}</span>
              <span className="mt-1 block max-w-40 font-semibold">would be late at once</span>
            </p>
            <div>
              <p className="font-semibold">{many(preview.affected, "complaint changes", "complaints change")}. One can be in several lines.</p>
              <ul className="mt-2 divide-y divide-slate-200">
                {lines.map(([n, says]) => (
                  <li key={says} className="grid grid-cols-[3rem_minmax(0,1fr)] py-1.5">
                    <strong className="font-semibold tabular-nums">{n}</strong>
                    <span>{says}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        <div className="mt-7 flex flex-wrap gap-3">
          <button type="button" className="btn btn-primary" disabled={busy} onClick={onApprove}>{busy ? "Changing the rules" : `Approve ${preview.version}`}</button>
          <button type="button" className="btn" disabled={busy} onClick={onCancel}>Cancel</button>
        </div>
      </div>

      {preview.rows.length > 0 && (
        <div className="border-t border-slate-200">
          <h3 className="px-6 pb-2 pt-5 font-semibold sm:px-8">Complaint by complaint</h3>
          <ul className="max-h-[36rem] divide-y divide-slate-200 overflow-y-auto">
            {preview.rows.map((row) => <Row key={row.grievance_id} row={row} departments={preview.departments} categories={categories} />)}
          </ul>
          {preview.rows.length < preview.affected && (
            <p className="border-t border-slate-200 px-6 py-4 sm:px-8">
              <button type="button" className="btn" disabled={loading} onClick={() => { setLoading(true); void onMore().finally(() => setLoading(false)); }}>
                Show more ({preview.affected - preview.rows.length} left)
              </button>
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function Row({ row, departments, categories }: { row: PreviewRow; departments: Record<string, string>; categories: Category[] }) {
  const [from, to] = row.department;
  const [before, after] = row.due_at;
  return (
    <li className="grid gap-x-8 gap-y-2 px-6 py-4 sm:px-8 md:grid-cols-[13rem_minmax(0,1fr)]">
      <div>
        <a className="record-link" href={`#/case/${row.grievance_id}`}>{row.grievance_id}</a>
        <p className="text-slate-600">{row.private ? "Private complaint" : categories.find((c) => c.category_id === row.category_id)?.subcategory ?? row.category_id}</p>
        <p className="text-slate-600">Filed {day(row.filed_at)}</p>
        {row.newly_overdue && <p className="mt-1"><span className="tag bg-rose-600 text-white">Late at once</span></p>}
      </div>
      <dl className="grid grid-cols-[6rem_minmax(0,1fr)] gap-x-4 gap-y-1">
        <dt className="text-slate-600">Office</dt>
        <dd>{from === to ? departments[from] ?? from : <><s className="text-slate-600">{departments[from] ?? from}</s> <strong className="font-semibold">{departments[to] ?? to}</strong></>}
          {row.kept_by_officer && " (an officer chose it)"}</dd>
        <dt className="text-slate-600">Last day</dt>
        <dd>{before === after ? day(before) : <><s className="text-slate-600">{day(before)}, {many(row.sla_days[0], "day", "days")}</s> <strong className="font-semibold">{day(after)}, {many(row.sla_days[1], "day", "days")}</strong></>}</dd>
        {row.asks.length > 0 && <><dt className="text-slate-600">New question</dt><dd>{row.asks.map((q) => q.question).join(" ")}</dd></>}
        {row.changes.includes("review") && <><dt className="text-slate-600">Also</dt><dd>An officer has to look at it first.</dd></>}
        {row.changes.includes("protected") && <><dt className="text-slate-600">Also</dt><dd>The identity and the exact place are hidden.</dd></>}
      </dl>
    </li>
  );
}
