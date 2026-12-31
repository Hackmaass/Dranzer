import { useCallback, useEffect, useState, type FormEvent } from "react";
import type { Category } from "../lib/api";
import { extensions, messageOf, type RecurringPlace } from "../lib/extensions";
import { formatDay } from "../lib/plainEnglish";
import { LoadFailed } from "./ui";

const SURE = { low: "Weak sign", medium: "Likely", strong: "Strong sign" };
const date = (iso: string) => formatDay(iso, { year: "numeric" });

/** The same damage came back after a repair. Five reports of one leak are not in this list. */
export function RecurringPlaces({ token, categories, notify }: { token: string; categories: Category[]; notify: (text: string) => void }) {
  const [places, setPlaces] = useState<RecurringPlace[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [all, setAll] = useState(false);
  const load = useCallback(async () => {
    try {
      const { findings } = await extensions.recurring(token);
      setPlaces(findings.sort((a, b) => Number(!!a.decision) - Number(!!b.decision) || b.urgency - a.urgency));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);

  if (failed && !places) return <LoadFailed what="The recurring places" onRetry={() => void load()} />;
  return (
    <section aria-labelledby="recurring-title">
      <h2 id="recurring-title" className="section-title">Places where it breaks again {places && `(${places.length})`}</h2>
      <p className="prose-line mt-1 text-slate-600">
        The same damage, repaired and broken again within a year. Many reports of one damage count once. The past cases are made up for practice.
      </p>
      {!places ? (
        <div className="skeleton mt-4 h-40" role="status" aria-label="Looking for recurring places" />
      ) : places.length === 0 ? (
        <p className="panel mt-4 p-6">No damage came back after a repair.</p>
      ) : (
        <>
          <div className="panel mt-4 divide-y divide-slate-200">
            {(all ? places : places.slice(0, 8)).map((place) => (
              <details key={place.key} className="disclosure">
                <summary>
                  <span>
                    {categories.find((c) => c.category_id === place.category_id)?.subcategory ?? place.category_id}, {place.place}
                    <span className="block text-sm font-normal text-slate-600">
                      {place.taluka}. Broke {place.incident_count} times, {place.report_count} reports. {place.decision ? (place.decision.decision === "accept" ? "Inspection agreed" : "Inspection refused") : SURE[place.strength]}
                    </span>
                  </span>
                </summary>
                <div className="space-y-4 px-5 pb-6 sm:px-6">
                  <ol className="list-decimal space-y-2 pl-5">
                    {place.incidents.map((reports) => {
                      const repaired = reports.map((r) => r.repaired).filter(Boolean).sort().at(-1);
                      return (
                        <li key={reports[0].id}>
                          Reported {date(reports[0].date)}, {repaired ? `repaired ${date(repaired)}` : "not repaired yet"}
                          <span className="block text-slate-600"><Ids ids={reports.map((r) => r.id)} /></span>
                        </li>
                      );
                    })}
                  </ol>
                  {place.repair_held_days.length > 0 && (
                    <p className="prose-line">
                      <strong className="font-semibold">How long the repairs held:</strong> {place.repair_held_days.join(", then ")} days.
                      {place.trend === "shorter" && " Each one holds for a shorter time."}
                      {place.again_by && ` At this pace it breaks again around ${date(place.again_by)}. This is only an estimate.`}
                    </p>
                  )}
                  {place.related.length > 0 && <p>Other damage at the same place: <Ids ids={place.related.map((r) => r.id)} /></p>}
                  <p className="prose-line"><strong className="font-semibold">Possible cause:</strong> {place.cause}</p>
                  <p className="prose-line"><strong className="font-semibold">What speaks against it:</strong> {place.against}</p>
                  <p className="prose-line"><strong className="font-semibold">Proposal:</strong> {place.proposal}</p>
                  {place.decision ? (
                    <p>{place.decision.decision === "accept" ? "Agreed" : "Refused"} on {date(place.decision.at)}: {place.decision.reason}</p>
                  ) : (
                    <Decide
                      onDecide={async (decision, reason) => {
                        await extensions.decidePlace(token, place.key, decision, reason);
                        notify(decision === "accept" ? "Inspection agreed." : "Proposal refused.");
                        await load();
                      }}
                    />
                  )}
                </div>
              </details>
            ))}
          </div>
          {places.length > 8 && (
            <button type="button" className="btn mt-4" onClick={() => setAll((now) => !now)}>{all ? "Show fewer" : `Show all ${places.length}`}</button>
          )}
        </>
      )}
    </section>
  );
}

/** Past cases have no page of their own. */
const Ids = ({ ids }: { ids: string[] }) => (
  <span className="inline-flex flex-wrap gap-x-3">
    {ids.map((id) => (/^GRV-\d{4}-/.test(id) ? <a key={id} className="record-link" href={`#/case/${id}`}>{id}</a> : <span key={id}>{id}</span>))}
  </span>
);

function Decide({ onDecide }: { onDecide: (decision: "accept" | "refuse", reason: string) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const pressed = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const reason = String(new FormData(event.currentTarget).get("reason")).trim();
    setBusy(true);
    setError("");
    try {
      await onDecide(pressed?.value === "refuse" ? "refuse" : "accept", reason);
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };
  return (
    <form className="space-y-3" onSubmit={(event) => void submit(event)}>
      <label className="block max-w-xl">
        <span className="label">Reason for your decision</span>
        <input name="reason" className="field" required minLength={3} maxLength={500} />
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="submit" value="accept" className="btn" disabled={busy}>Agree to an inspection</button>
        <button type="submit" value="refuse" className="btn" disabled={busy}>Refuse</button>
      </div>
      {error && <p role="alert" className="text-rose-700">{error}</p>}
    </form>
  );
}
