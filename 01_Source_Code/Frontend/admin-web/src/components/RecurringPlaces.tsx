import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Category, type FieldWorker } from "../lib/api";
import { extensions, messageOf, type Inspection, type InspectionState, type RecurringPlace } from "../lib/extensions";
import { formatDay } from "../lib/plainEnglish";
import { LoadFailed } from "./ui";

const SURE = { low: "Weak sign", medium: "Likely", strong: "Strong sign" };
const WORK: Record<InspectionState, string> = {
  assigned: "Given, not started", started: "Being inspected", submitted: "Waits for your check", returned: "Sent back to the worker", verified: "Checked and finished",
};
const date = (iso: string) => formatDay(iso, { year: "numeric" });

/** What waits for the head of the district comes first, and real places come before the practice cases. */
const turn = (place: RecurringPlace) =>
  place.inspection?.state === "submitted" ? 0 : (place.decision ? 3 : 1) + (place.live ? 0 : 1);

/** The same damage came back after a repair. Five reports of one leak are not in this list. */
export function RecurringPlaces({ token, categories, notify }: { token: string; categories: Category[]; notify: (text: string) => void }) {
  const [places, setPlaces] = useState<RecurringPlace[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [all, setAll] = useState(false);
  const load = useCallback(async () => {
    try {
      const { findings } = await extensions.recurring(token);
      setPlaces(findings.sort((a, b) => turn(a) - turn(b) || b.urgency - a.urgency));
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
                      {place.taluka}. Broke {place.incident_count} times, {place.report_count} reports. {place.inspection ? `Inspection ${place.inspection.number}: ${WORK[place.inspection.state]}` : place.decision ? (place.decision.decision === "accept" ? "Inspection agreed" : "Inspection refused") : SURE[place.strength]}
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
                  {place.unclear.length > 0 && <p>Reported before the repair, maybe the same damage: <Ids ids={place.unclear.map((r) => r.id)} /></p>}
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
                  {place.departments.length > 1 && <p className="prose-line">Responsible over time: {place.departments.map((d) => categories.find((c) => c.responsible_department_id === d)?.responsible_department ?? d).join(", then ")}. The history stays with the place.</p>}
                  {place.inspection && (
                    <Work
                      work={place.inspection}
                      onCheck={async (result, note) => {
                        await extensions.checkInspection(token, place.inspection!.number, result, note);
                        notify(result === "verified" ? "Inspection checked." : "Sent back to the worker.");
                        await load();
                      }}
                    />
                  )}
                  {place.decision && !(place.decision.decision === "accept" && !place.inspection && place.live) ? (
                    <p>{place.decision.decision === "accept" ? "Agreed" : "Refused"} on {date(place.decision.at)}: {place.decision.reason}</p>
                  ) : (
                    <Decide
                      token={token}
                      place={place}
                      onDecide={async (decision, reason, work) => {
                        await extensions.decidePlace(token, place.key, decision, reason, work);
                        notify(decision === "refuse" ? "Proposal refused." : work.officer_id ? "The field worker has the inspection now." : "Inspection agreed.");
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

/** Who has the inspection, everything that happened with it, and the check at the end. */
function Work({ work, onCheck }: { work: Inspection; onCheck: (result: "verified" | "returned", note: string) => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const pressed = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const note = String(new FormData(event.currentTarget).get("note")).trim();
    setBusy(true);
    setError("");
    try {
      await onCheck(pressed?.value === "returned" ? "returned" : "verified", note);
    } catch (err) {
      setError(messageOf(err));
    }
    setBusy(false);
  };
  return (
    <div className="space-y-3">
      <p><strong className="font-semibold">Inspection {work.number}</strong>, with {work.name} until {date(work.due_at)}</p>
      <ol className="divide-y divide-slate-200 border-y border-slate-200">
        {work.history.map((step, n) => (
          <li key={n} className="grid gap-x-4 py-2 sm:grid-cols-[8rem_minmax(0,1fr)]">
            <span className="text-slate-600">{date(step.at)}</span>
            <span>{WORK[step.state]}, {step.by}{step.note && <span className="block">{step.note}</span>}</span>
          </li>
        ))}
      </ol>
      {work.state === "submitted" && (
        <form className="space-y-3" onSubmit={(event) => void submit(event)}>
          <label className="block max-w-xl">
            <span className="label">What you checked, or what is missing</span>
            <input name="note" className="field" required minLength={3} maxLength={1000} />
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="submit" value="verified" className="btn" disabled={busy}>Confirm the inspection</button>
            <button type="submit" value="returned" className="btn" disabled={busy}>Send it back</button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="text-rose-700">{error}</p>}
    </div>
  );
}

function Decide({ token, place, onDecide }: {
  token: string;
  place: RecurringPlace;
  onDecide: (decision: "accept" | "refuse", reason: string, work: { officer_id?: string; days?: number }) => Promise<void>;
}) {
  const [workers, setWorkers] = useState<FieldWorker[]>([]);
  const office = place.departments.at(-1);
  useEffect(() => {
    if (place.live && office) void api.getFieldWorkers(token, office).then(setWorkers).catch(() => setWorkers([]));
  }, [token, office, place.live]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const pressed = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const form = new FormData(event.currentTarget);
    const reason = String(form.get("reason")).trim();
    const refuse = pressed?.value === "refuse";
    const worker = String(form.get("worker") ?? "");
    if (!refuse && workers.length && !worker) return setError("Choose who does the inspection.");
    setBusy(true);
    setError("");
    try {
      await onDecide(refuse ? "refuse" : "accept", reason, refuse || !worker ? {} : { officer_id: worker, days: Number(form.get("days")) });
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };
  return (
    <form className="space-y-3" onSubmit={(event) => void submit(event)}>
      <label className="block max-w-xl">
        <span className="label">{place.live ? "Reason, and what to look at" : "Reason for your decision"}</span>
        <input name="reason" className="field" required minLength={3} maxLength={500} defaultValue={place.decision?.reason} />
      </label>
      {workers.length > 0 && (
        <div className="flex flex-wrap gap-4">
          <label className="block">
            <span className="label">Who does it</span>
            <select name="worker" className="field" defaultValue="">
              <option value="">Choose a field worker</option>
              {workers.map((w) => <option key={w.officer_id} value={w.officer_id}>{w.full_name}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="label">Days</span>
            <input name="days" type="number" className="field w-24" min={1} max={90} defaultValue={7} required />
          </label>
        </div>
      )}
      {!place.live && <p className="text-slate-600">These are made-up past cases, so nobody is sent out.</p>}
      {place.live && workers.length === 0 && <p className="text-slate-600">This office has no field worker yet. You can agree now and choose one later.</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" value="accept" className="btn" disabled={busy}>Agree to an inspection</button>
        {!place.decision && <button type="submit" value="refuse" className="btn" disabled={busy}>Refuse</button>}
      </div>
      {error && <p role="alert" className="text-rose-700">{error}</p>}
    </form>
  );
}
