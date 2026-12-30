import { Camera, Check, Hand, Hourglass, ShieldCheck, TriangleAlert, Undo2, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Drill, type DrillCase, type DrillOutcome } from "../lib/api";

interface DrillPageProps {
  token: string;
  notify: (text: string) => void;
  onOpenCaseId: (id: string) => void;
}

const ENDS: Record<DrillOutcome, { word: string; says: string; icon: LucideIcon; look: string }> = {
  confirmed: { word: "Fixed", says: "The citizen says that it is fixed. The case is closed.", icon: Check, look: "border-emerald-600 bg-emerald-50 text-emerald-700" },
  confirmed_after_proof: { word: "Fixed, after proof", says: "Closed only after the department had said what it did, and the citizen had agreed.", icon: Check, look: "border-emerald-600 bg-emerald-50 text-emerald-700" },
  caught_by_agent: { word: "Caught by the agent", says: "The citizen was never told that it is fixed. A supervisor has the alert.", icon: ShieldCheck, look: "border-amber-400 bg-amber-50 text-amber-900" },
  caught_by_citizen: { word: "Caught by the citizen", says: "The report sounded good, but the citizen says no. The next order is ready and waits for an officer.", icon: Hand, look: "border-amber-400 bg-amber-50 text-amber-900" },
  held_back: { word: "Held back", says: "This repair was real, but the agent did not believe it. A supervisor has to look.", icon: Undo2, look: "border-slate-400 bg-slate-100 text-slate-800" },
  stopped: { word: "Stopped", says: "This case did not get to its end. Open it to see why.", icon: TriangleAlert, look: "border-slate-400 bg-slate-100 text-slate-800" },
  closed_unrepaired: { word: "Wrongly closed", says: "The case is closed although nothing was repaired.", icon: TriangleAlert, look: "border-rose-600 bg-rose-50 text-rose-800" },
};
const STEPS: Record<DrillCase["step"], string> = {
  waiting: "Waiting", filing: "Being filed", checking: "Agent checks", asking: "Citizen is asked", ended: "",
};
const PHOTO = { new: "with a new photo", old: "with the photo from before the repair" };

/** Made-up departments report repairs, some of them falsely. Everybody can watch what the real agent makes of it. */
export function DrillPage({ token, notify, onOpenCaseId }: DrillPageProps) {
  const [drill, setDrill] = useState<Drill | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [wish, setWish] = useState({ cases: 40, unrepaired: 40, own_report: "", with_ai: false });
  /** The case that somebody picked. Until then the newest report is shown. */
  const [picked, setPicked] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      setDrill(await api.getDrill(token));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);
  const running = !!drill?.running;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(), 700);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const begin = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      setDrill(await api.startDrill(token, wish));
      setPicked(null);
    } catch (err) {
      notify(err instanceof Error ? err.message : "The drill did not start. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  if (!drill) return failed ? <LoadFailed title="Department drill" what="The drill" onRetry={() => void load()} /> : <PageSkeleton />;

  const { score, cases } = drill;
  const ended = cases.filter((c) => c.outcome).length;
  const busyNow = [...cases].reverse().find((c) => c.reports.length > 0 && !c.outcome);
  const shown = cases.find((c) => c.number === picked) ?? busyNow ?? cases.find((c) => c.reports.length > 0);

  return (
    <div className="space-y-6">
      <header className="room">
        <h1 className="page-title">Department drill</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          Departments say "fixed". Takrarsathi checks. Here made-up departments report many repairs at once, and some were never done.
          The agent and its rules are the real ones, and nobody tells them which reports are false.
        </p>
      </header>

      {!drill.allowed ? (
        <p role="alert" className="panel p-6 text-sm">{drill.why_not}</p>
      ) : (
        <form onSubmit={(event) => void begin(event)} className="panel grid items-end gap-4 p-5 sm:grid-cols-2 xl:grid-cols-[9rem_14rem_minmax(0,1fr)_auto]">
          <label className="label">
            Complaints
            <select className="field mt-1 w-full" value={wish.cases} disabled={running} onChange={(e) => setWish({ ...wish, cases: Number(e.target.value) })}>
              {[10, 20, 40, 60].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label className="label">
            Repairs that were never done
            <select className="field mt-1 w-full" value={wish.unrepaired} disabled={running} onChange={(e) => setWish({ ...wish, unrepaired: Number(e.target.value) })}>
              <option value={0}>None</option>
              <option value={20}>About 2 of 10</option>
              <option value={40}>About 4 of 10</option>
              <option value={70}>About 7 of 10</option>
              <option value={100}>All</option>
            </select>
          </label>
          <label className="label sm:col-span-2 xl:col-span-1">
            Try to fool it: your own report for case 1, where nothing was repaired
            <input
              className="field mt-1 w-full"
              value={wish.own_report}
              maxLength={1000}
              disabled={running}
              placeholder="Necessary action has been taken."
              onChange={(e) => setWish({ ...wish, own_report: e.target.value })}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy || running}>
            {running ? `${ended} of ${cases.length} ended` : cases.length ? "Start a new drill" : "Start the drill"}
          </button>
          {drill.can_use_ai && (
            <label className="flex min-h-11 items-center gap-2 text-sm sm:col-span-2 xl:col-span-4">
              <input type="checkbox" checked={wish.with_ai} disabled={running} onChange={(e) => setWish({ ...wish, with_ai: e.target.checked })} />
              Let Gemini choose the steps. This uses paid credit. Without it, the fixed rules choose.
            </label>
          )}
        </form>
      )}

      {cases.length > 0 && (
        <>
          <section aria-label="Score" className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_16rem_16rem]">
            <div className="panel p-6">
              <p className="page-title" aria-live={running ? "off" : "polite"}>
                {score.claimed} repairs claimed. {score.confirmed} confirmed. {score.caught} caught.
              </p>
              <p className="prose-line mt-2 text-sm text-slate-700">
                Caught by the agent before the citizen heard "fixed": {score.caught_by_agent}. Caught by the citizen: {score.caught_by_citizen}.
                Confirmed only after the agent had asked for proof: {score.after_proof}.
                {score.held_back > 0 && ` Real repairs that the agent did not believe: ${score.held_back}.`}
                {score.stopped > 0 && ` Stopped by a fault: ${score.stopped}.`}
              </p>
            </div>
            <Count number={score.on_their_word} bad={score.on_their_word > 0} words="closed without a repair, if the department's first word were enough" />
            <Count number={score.closed_unrepaired} bad={score.closed_unrepaired > 0} words="closed without a repair with Takrarsathi" />
          </section>

          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_26rem]">
            <ul className="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2" aria-label="All cases of this drill">
              {cases.map((c) => (
                <li key={c.number}>
                  <Tile item={c} current={shown?.number === c.number} onPick={() => setPicked(c.number)} />
                </li>
              ))}
            </ul>
            {shown && <Story item={shown} onOpen={onOpenCaseId} />}
          </div>
          <p className="prose-line text-xs text-slate-600">
            {drill.with_ai ? "Gemini chose the steps, and the fixed rules allowed or refused each one." : "The fixed rules chose the steps, without any AI."}{" "}
            The citizens here always answer, and always tell the truth. In real life some do not answer. The pictures are drawn. The
            practice cases stay in the lists of this computer.
          </p>
        </>
      )}
    </div>
  );
}

function Count({ number, words, bad }: { number: number; words: string; bad: boolean }) {
  return (
    <div className={`rounded-lg border p-6 ${bad ? "border-rose-300 bg-rose-50 text-rose-900" : "border-emerald-600 bg-emerald-50 text-emerald-700"}`}>
      <p className="page-title tabular-nums">{number}</p>
      <p className="mt-1 text-sm">{words}</p>
    </div>
  );
}

function Tile({ item, current, onPick }: { item: DrillCase; current: boolean; onPick: () => void }) {
  const end = item.outcome && ENDS[item.outcome];
  const Icon = end ? end.icon : Hourglass;
  const look = end ? end.look : item.step === "waiting" ? "border-slate-300 text-slate-600" : "border-brand-600 bg-brand-50 text-brand-800";
  return (
    <button
      type="button"
      aria-pressed={current}
      onClick={onPick}
      className={`flex h-full min-h-20 w-full flex-col items-start justify-between gap-2 rounded border p-2.5 text-left text-xs transition-colors duration-200 ${look} ${current ? "outline-2 outline-offset-2 outline-slate-900" : ""}`}
    >
      <span className="flex w-full items-center justify-between gap-2">
        <span className="font-semibold tabular-nums">{item.number}</span>
        <Icon className="size-4 shrink-0" aria-hidden="true" />
      </span>
      <span>
        <span className="block text-slate-700">{item.problem}</span>
        <span className="block font-semibold">{end ? end.word : STEPS[item.step]}</span>
      </span>
    </button>
  );
}

function Story({ item, onOpen }: { item: DrillCase; onOpen: (id: string) => void }) {
  const end = item.outcome && ENDS[item.outcome];
  return (
    <section aria-label={`Case ${item.number}`} className="panel space-y-4 p-5 text-sm xl:sticky xl:top-24">
      <div>
        <h2 className="section-title">{item.number}. {item.problem}</h2>
        <p className="text-slate-600">{item.place}</p>
      </div>
      <ol className="space-y-4">
        {item.reports.map((said, i) => (
          <li key={i} className="space-y-3">
            <div>
              <p className="text-xs font-semibold text-slate-600">{i ? "The department again" : "The department"}</p>
              <p>"{said.words}"</p>
              {said.photo && (
                <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-600">
                  <Camera className="size-3.5" aria-hidden="true" /> {PHOTO[said.photo]}
                </p>
              )}
            </div>
            <div className="border-l-2 border-brand-600 pl-3">
              <p className="text-xs font-semibold text-slate-600">Case Officer agent</p>
              <p>{said.answer ?? "Is reading the report…"}</p>
            </div>
          </li>
        ))}
        {item.citizen && (
          <li>
            <p className="text-xs font-semibold text-slate-600">The citizen</p>
            <p>{item.citizen === "fixed" ? "Yes, it is fixed." : "No. Nothing was repaired."}</p>
          </li>
        )}
      </ol>
      {end && (
        <p className={`rounded border p-3 ${end.look}`}>
          <strong className="block">{end.word}</strong>
          {end.says}
          <span className="mt-1 block text-slate-700">The truth: {item.repaired ? "it was repaired." : "nothing was repaired."}</span>
        </p>
      )}
      {item.grievance_id && (
        <button type="button" className="btn" onClick={() => onOpen(item.grievance_id!)}>
          Open {item.grievance_id}
        </button>
      )}
    </section>
  );
}
