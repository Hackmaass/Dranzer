import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Segments } from "../components/Segments";
import { PolicyPreview } from "../components/PolicyPreview";
import { Disclosure, LoadFailed, PageSkeleton } from "../components/ui";
import { extensions, faultsOf, messageOf, type Activated, type Fault, type PolicyOverview, type PolicyPreview as Preview, type PolicyTry } from "../lib/extensions";
import type { Category } from "../lib/api";
import { formatTime } from "../lib/plainEnglish";

const FILES = [
  ["departments", "Offices (department_directory.csv)"],
  ["categories", "Types of complaint (grievance_category_master.csv)"],
  ["local_rules", "Rules for single talukas (local_rules.csv)"],
  ["fields", "Questions to the citizen (fields.csv)"],
] as const;
const many = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;

/** The outcome of the last try: what changed, or every row that is wrong. */
type Outcome = { good: Activated } | { refused: string; faults: Fault[] };

export function RulesPage({ token, categories, onActivated }: { token: string; categories: Category[]; onActivated: () => void }) {
  const [rules, setRules] = useState<PolicyOverview | null>(null);
  const [log, setLog] = useState<PolicyTry[]>([]);
  const [failed, setFailed] = useState(false);
  const [chosen, setChosen] = useState("");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  // The preview, and exactly the rules it was made from: a version of the server, or the four chosen files.
  const [preview, setPreview] = useState<{ found: Preview; rules: string | FormData } | null>(null);
  const result = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const [now, tries] = await Promise.all([extensions.rules(token), extensions.rulesLog(token)]);
      setRules(now);
      setLog(tries);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    if (outcome) result.current?.focus();
  }, [outcome]);

  const change = async (work: () => Promise<Activated>) => {
    setBusy(true);
    setOutcome(null);
    try {
      setOutcome({ good: await work() });
      setChosen("");
      setPreview(null);
      onActivated();
    } catch (err) {
      setOutcome({ refused: messageOf(err), faults: faultsOf(err) });
    } finally {
      await load();
      setBusy(false);
    }
  };

  const look = async (wanted: string | FormData) => {
    setBusy(true);
    setOutcome(null);
    setPreview(null);
    try {
      setPreview({ found: await extensions.previewRules(token, wanted), rules: wanted });
    } catch (err) {
      setOutcome({ refused: messageOf(err), faults: faultsOf(err) });
    } finally {
      setBusy(false);
    }
  };
  const approve = async ({ found, rules: wanted }: { found: Preview; rules: string | FormData }) => {
    if (wanted instanceof FormData) wanted.set("plan", found.plan);
    await change(() => (wanted instanceof FormData ? extensions.uploadRules(token, wanted) : extensions.useRules(token, wanted, undefined, found.plan)));
  };
  const more = async () => {
    if (!preview) return;
    const next = await extensions.previewRules(token, preview.rules, preview.found.rows.length).catch(() => null);
    // The complaints changed in between: show the new comparison from its beginning, never a mix of two.
    if (next?.plan === preview.found.plan) setPreview({ ...preview, found: { ...preview.found, rows: [...preview.found.rows, ...next.rows] } });
    else await look(preview.rules);
  };

  if (!rules) return failed ? <LoadFailed title="Rules" what="The rules" onRetry={() => void load()} /> : <PageSkeleton />;

  const upload = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void look(form);
  };

  return (
    <div className="space-y-8 text-sm">
      <header className="room">
        <h1 className="page-title">Rules</h1>
        <p className="prose-line mt-1 text-slate-600">
          Which office does what, how many days it has, and what the citizen is asked. New rules count at once, also for open complaints.
        </p>
      </header>

      {outcome && (
        <div ref={result} tabIndex={-1} role={"good" in outcome ? "status" : "alert"} className="panel overflow-hidden outline-none">
          {"good" in outcome ? (
            <p className="bg-emerald-50 p-5 text-emerald-900 sm:px-6">
              <strong className="font-semibold">
                {outcome.good.result === "repeated" ? `${outcome.good.version} counted already. Nothing changed.` : `${outcome.good.version} counts now, instead of ${outcome.good.before}.`}
              </strong>{" "}
              {outcome.good.result === "activated" && outcome.good.reconciled && (
                <span>As in the preview: {outcome.good.reconciled.applied} of {outcome.good.reconciled.planned}.{outcome.good.reconciled.changed_since > 0 && ` ${outcome.good.reconciled.changed_since} changed since then.`} </span>
              )}
              {outcome.good.result === "activated" &&
                `${many(outcome.good.cases_checked ?? 0, "open complaint was", "open complaints were")} checked, ${outcome.good.cases_changed?.length ?? 0} changed.${outcome.good.cases_waiting ? ` ${outcome.good.cases_waiting} follow in the next minutes.` : ""}`}
            </p>
          ) : (
            <>
              <p className="bg-rose-50 p-5 font-semibold text-rose-800 sm:px-6">{outcome.refused}</p>
              <Faults faults={outcome.faults} />
            </>
          )}
        </div>
      )}

      <div className="grid items-start gap-x-10 gap-y-8 xl:grid-cols-[minmax(0,1fr)_28rem]">
      <div className="min-w-0 space-y-10">
      <section className="panel p-6 sm:p-8" aria-labelledby="rules-now">
        <h2 id="rules-now" className="section-title">Rules {rules.active} count now</h2>
        <p className="mt-1">
          {rules.types} types of complaint, {rules.departments} offices, {many(rules.local_rules, "rule", "rules")} for single talukas and {many(rules.questions.length, "extra question", "extra questions")}.
          {rules.since && ` Since ${formatTime(rules.since)}.`}
        </p>
        <div className="mt-5 flex flex-wrap items-end gap-4">
          <div>
            <p className="label" id="rules-choose">Change to</p>
            <Segments role="group" aria-labelledby="rules-choose">
              {rules.supplied.map((version) => (
                <button key={version} type="button" className="choice" aria-pressed={(chosen || rules.active) === version} disabled={busy} onClick={() => { setChosen(version); setPreview(null); }}>
                  {version}
                </button>
              ))}
            </Segments>
          </div>
          <button type="button" className="btn btn-primary" disabled={busy || !chosen || chosen === rules.active} onClick={() => void look(chosen)}>
            {busy ? "Checking the rules" : chosen && chosen !== rules.active ? `See what ${chosen} changes` : "Choose other rules"}
          </button>
        </div>
        <p className="mt-3 text-slate-600">All four files are checked first. If one row is wrong, nothing changes. You see every open complaint that would change before you approve.</p>
      </section>

      {preview && (
        <PolicyPreview preview={preview.found} categories={categories} busy={busy} onApprove={() => void approve(preview)} onCancel={() => { setPreview(null); setChosen(""); }} onMore={more} />
      )}

      <section className="panel pb-2" aria-labelledby="rules-types">
        <h2 id="rules-types" className="section-title px-6 pb-3 pt-5 sm:px-8">Who does what, and how fast</h2>
        <ul className="border-t border-slate-200 2xl:columns-2 2xl:gap-0">
          {categories.map((c) => (
            <li key={c.category_id} className="grid break-inside-avoid grid-cols-[minmax(0,1fr)_auto] gap-x-4 border-b border-slate-200 px-6 py-2.5 sm:px-8">
              <span className="font-semibold">{c.subcategory}</span>
              <span className="font-semibold tabular-nums">{many(c.sla_days, "day", "days")}</span>
              <span className="text-slate-600">{c.responsible_department}</span>
              <span className="text-right text-slate-600">{c.sensitive && "private"}</span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="rules-log">
        <h2 id="rules-log" className="section-title">Every try</h2>
        {log.length === 0 ? (
          <p className="mt-1 text-slate-600">The rules were never changed.</p>
        ) : (
          <ol className="@container panel mt-4 divide-y divide-slate-200">
            {log.map((entry, n) => (
              <li key={`${entry.at}-${n}`} className="record">
                <span className="text-slate-600">{formatTime(entry.at)}</span>
                <div>
                  <p>{entry.result === "activated" ? `${entry.version} counts` : entry.result === "repeated" ? `${entry.version} counted already` : `${entry.version} was refused, ${entry.active} stayed`}</p>
                  {!!entry.faults?.length && (
                    <details className="mt-1">
                      <summary className="cursor-pointer font-semibold underline underline-offset-4">{many(entry.faults.length, "mistake", "mistakes")}</summary>
                      <Faults faults={entry.faults} />
                    </details>
                  )}
                </div>
                <span className="text-slate-600">{entry.by}</span>
              </li>
            ))}
          </ol>
        )}
      </section>
      </div>
      <section className="panel divide-y divide-slate-200" aria-label="More about the rules">
        <Disclosure title="Upload new rules" note="Four files">
          <form className="space-y-4" onSubmit={upload}>
            <label className="block max-w-40">
              <span className="label">Version</span>
              <input name="version" className="field" required pattern="V[0-9]{1,4}" placeholder="V5" />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              {FILES.map(([name, title]) => (
                <label key={name} className="block">
                  <span className="label">{title}</span>
                  <input name={name} type="file" accept=".csv,text/csv" className="field" required />
                </label>
              ))}
            </div>
            <button type="submit" className="btn" disabled={busy}>See what these files change</button>
          </form>
        </Disclosure>
        {Object.keys(rules.bad_masters).length > 0 && (
          <Disclosure title="Try a faulty file" note="It is refused, and nothing changes">
            {Object.entries(rules.bad_masters).map(([version, names]) => (
              <div key={version} className="mb-4 last:mb-0">
                <p className="label">{version} with a mistake</p>
                <div className="flex flex-wrap gap-2">
                  {names.map((name) => (
                    <button key={name} type="button" className="btn" disabled={busy} onClick={() => void change(() => extensions.useRules(token, version, name))}>
                      {name.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase())}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </Disclosure>
        )}
        {rules.questions.length > 0 && (
          <Disclosure title="What the citizen is asked" note={String(rules.questions.length)}>
            <ul className="list-disc space-y-1 pl-5">{rules.questions.map((q) => <li key={q.field_id}>{q.question}</li>)}</ul>
          </Disclosure>
        )}
      </section>

      </div>
    </div>
  );
}

const Faults = ({ faults }: { faults: Fault[] }) => (
  <ul className="max-h-96 divide-y divide-slate-200 overflow-y-auto">
    {faults.map((fault, n) => (
      <li key={n} className="px-5 py-3 sm:px-6">
        <p>{fault.reason}</p>
        <p className="text-xs text-slate-600">{[fault.file, fault.row && `row ${fault.row}`, fault.column && `column ${fault.column}`].filter(Boolean).join(", ")}</p>
      </li>
    ))}
  </ul>
);
