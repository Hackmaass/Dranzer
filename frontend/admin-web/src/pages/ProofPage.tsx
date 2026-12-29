import { CheckCircle2, ShieldAlert } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Category, type Proof, type Replay, type Tampered, type TamperHow } from "../lib/api";
import { formatTime } from "../lib/plainEnglish";

interface ProofPageProps {
  token: string;
  categories: Category[];
}

const RULES: Record<string, string> = {
  AUTO_WORKFLOW_APPROVED: "goes to the department at once",
  LOW_CONFIDENCE_HOLD: "waits for an officer: the AI was not sure",
  DUPLICATE_CLUSTER_ALERT: "waits for an officer: similar reports",
  MANDATORY_HUMAN_REVIEW: "a person must decide",
  URGENT_REVIEW: "a person must look first: somebody may need help now",
  INFORMATION_ANSWERED: "a question, answered from the official list",
};
const say = (rule: string) => RULES[rule] ?? rule;
const inFours = (code: string) => code.replace(/(.{4})(?=.)/g, "$1 ");
const short = (code = "") => code.slice(code.lastIndexOf(":") + 1).slice(0, 12);
const HOW: Array<{ id: TamperHow; label: string }> = [
  { id: "words", label: "Change the words" },
  { id: "words_and_code", label: "Change the words and make a new code for them" },
  { id: "remove", label: "Take the line out" },
];

/** Nobody has to believe us: change a copy of the log, or a copy of the rules, and look what happens. */
export function ProofPage({ token, categories }: ProofPageProps) {
  const [proof, setProof] = useState<Proof | null>(null);
  const [failed, setFailed] = useState(false);
  const [before, setBefore] = useState<number | undefined>();

  const load = useCallback(async () => {
    try {
      setProof(await api.getProof(token, before));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token, before]);
  useEffect(() => {
    void load();
  }, [load]);

  if (failed) return <LoadFailed title="Check it yourself" what="The log" onRetry={() => void load()} />;
  if (!proof) return <PageSkeleton />;
  return (
    <div className="space-y-10">
      <header className="room">
        <h1 className="page-title">Check it yourself</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          You need not believe us. Change a copy of the log or a copy of the rules here and see what happens. The real log and the
          real cases stay as they are.
        </p>
      </header>
      <Seal token={token} proof={proof} />
      <Tamper token={token} proof={proof} onOlder={setBefore} older={before !== undefined} />
      <Rules token={token} categories={categories} />
    </div>
  );
}

/** A result that a screen reader says, green or red, always with a sign and words. */
function Verdict({ good, title, children }: { good: boolean; title: string; children?: ReactNode }) {
  const Icon = good ? CheckCircle2 : ShieldAlert;
  return (
    <div role="status" className={`flex gap-3 rounded border p-4 text-sm ${good ? "border-emerald-600 bg-emerald-50 text-emerald-700" : "border-rose-300 bg-rose-50 text-rose-900"}`}>
      <Icon className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
      <div>
        <p className="font-semibold">{title}</p>
        {children}
      </div>
    </div>
  );
}

function Seal({ token, proof }: { token: string; proof: Proof }) {
  const [code, setCode] = useState("");
  const [answer, setAnswer] = useState<Awaited<ReturnType<typeof api.checkSeal>> | "failed" | null>(null);
  const check = async (event: FormEvent) => {
    event.preventDefault();
    setAnswer(await api.checkSeal(token, code).catch(() => "failed" as const));
  };
  return (
    <section className="space-y-4" aria-labelledby="seal">
      <h2 id="seal" className="section-title">1. Photograph the seal</h2>
      <Verdict good={proof.intact} title={proof.intact ? `All ${proof.lines} lines are as they were written` : `Line ${proof.broken_entry_id} was changed after it was written`} />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="panel p-5">
          <p className="text-sm text-slate-600">The seal now</p>
          <p className="page-title mt-1 font-mono tracking-wide">{proof.seal ? inFours(proof.seal.code) : "The log is empty"}</p>
          <p className="prose-line mt-2 text-sm text-slate-600">
            Each line carries the code of the line before it, so this one code stands for the whole log up to now. Take a photo of it.
          </p>
        </div>
        <form onSubmit={(event) => void check(event)} className="panel space-y-3 p-5">
          <label className="label">
            A seal from before
            <input className="field mt-1 w-full font-mono" value={code} required maxLength={60} onChange={(e) => setCode(e.target.value)} placeholder="1a2b 3c4d 5e6f 7a8b" />
          </label>
          <button type="submit" className="btn">Is it still in the log?</button>
          {answer === "failed" ? (
            <p role="alert" className="text-sm">That did not work. Please try again.</p>
          ) : answer && (
            answer.known && answer.intact ? (
              <Verdict good title="Yes. Nothing before this seal was changed or taken out">
                <p>It is from {formatTime(answer.created_at)}. {answer.lines_since} {answer.lines_since === 1 ? "line was" : "lines were"} added since.</p>
              </Verdict>
            ) : (
              <Verdict good={false} title={answer.known ? "This seal is there, but the log was changed" : "No. This seal is not in the log"}>
                {!answer.known && <p>Either the code was copied wrongly, or a line was changed or taken out.</p>}
              </Verdict>
            )
          )}
        </form>
      </div>
    </section>
  );
}

function Tamper({ token, proof, older, onOlder }: { token: string; proof: Proof; older: boolean; onOlder: (before?: number) => void }) {
  const lines = proof.newest_lines;
  const [line, setLine] = useState<number | null>(null);
  const [how, setHow] = useState<TamperHow>("words");
  const [words, setWords] = useState("");
  const [result, setResult] = useState<(Tampered & { changed: number; how: TamperHow }) | "failed" | null>(null);
  const picked = lines.find((row) => row.id === line);

  const pick = (id: number, text: string) => {
    setLine(id);
    setWords(text);
    setResult(null);
  };
  const go = async (event: FormEvent) => {
    event.preventDefault();
    if (!picked) return;
    try {
      setResult({ ...(await api.tryToTamper(token, { entry_id: picked.id, how, words })), changed: picked.id, how });
    } catch {
      setResult("failed");
    }
  };
  const found = result && result !== "failed" && result.found ? result : null;
  if (!lines.length) return null;

  return (
    <section className="space-y-4" aria-labelledby="tamper">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="tamper" className="section-title">2. Try to change the log</h2>
          <p className="prose-line mt-1 text-sm text-slate-600">Choose a line, change it on a copy, and the check looks for you.</p>
        </div>
        <span className="flex gap-2">
          {older && <button type="button" className="btn" onClick={() => onOlder(undefined)}>Newest lines</button>}
          <button type="button" className="btn" disabled={lines.length < 8} onClick={() => onOlder(lines[0].id)}>Older lines</button>
        </span>
      </div>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_26rem]">
        <ol className="panel divide-y divide-slate-200 text-sm">
          {lines.map((row) => {
            const gone = found?.how === "remove" && row.id === found.changed;
            const state = found?.entry_id === row.id ? "broken" : found && row.id > found.entry_id! ? "after" : "";
            return (
              <li key={row.id}>
                <label className={`flex cursor-pointer gap-3 px-5 py-3 ${state === "broken" ? "bg-rose-50" : row.id === line ? "bg-brand-50" : "hover:bg-slate-50"}`}>
                  <input type="radio" name="line" className="mt-1" checked={row.id === line} onChange={() => pick(row.id, row.decision_summary)} />
                  <span className="min-w-0 flex-1">
                    <span className={`block break-words ${gone ? "line-through" : ""}`}>
                      {found && found.how !== "remove" && row.id === found.changed ? words : row.decision_summary}
                    </span>
                    <span className="block text-xs text-slate-600">
                      Line {row.id}, {row.grievance_id}, {row.agent_or_user_name}, code {short(row.entry_hash)}
                    </span>
                    {state === "broken" && <strong className="mt-1 flex items-center gap-1.5 text-rose-800"><ShieldAlert className="size-4" aria-hidden="true" />The check stops here</strong>}
                    {state === "after" && <span className="block text-xs font-semibold text-rose-800">No longer proven</span>}
                  </span>
                </label>
              </li>
            );
          })}
        </ol>
        <form onSubmit={(event) => void go(event)} className="panel space-y-4 p-5 xl:sticky xl:top-6">
          <fieldset className="space-y-2 text-sm">
            <legend className="label">What an attacker does{picked ? ` with line ${picked.id}` : ""}</legend>
            {HOW.map((item) => (
              <label key={item.id} className="flex min-h-9 items-center gap-2">
                <input type="radio" name="how" checked={how === item.id} onChange={() => { setHow(item.id); setResult(null); }} /> {item.label}
              </label>
            ))}
          </fieldset>
          {how !== "remove" && (
            <label className="label">
              The new words
              <textarea className="field mt-1 w-full" rows={3} maxLength={2000} value={words} disabled={!picked} onChange={(e) => { setWords(e.target.value); setResult(null); }} />
            </label>
          )}
          <button type="submit" className="btn btn-primary w-full" disabled={!picked || (how !== "remove" && words === picked.decision_summary)}>
            {picked ? "Do it on a copy" : "First choose a line"}
          </button>
          {result === "failed" && <p role="alert" className="text-sm">That did not work. Please try again.</p>}
          {found && (
            <Verdict good={false} title={`Found at line ${found.entry_id}`}>
              <p>
                {found.why === "CHANGED"
                  ? `The line carries the code ${short(found.code_in_the_log)}, but its words now give ${short(found.code_of_these_words)}.`
                  : "This line carries the code of the line that stood before it. That line is no longer there as it was."}
                {found.after_it! > 0 && ` The ${found.after_it} lines after it are no longer proven either.`}
              </p>
            </Verdict>
          )}
          {result && result !== "failed" && !result.found && (
            <Verdict good={false} title={result.seal_still_there ? "Nothing changed" : "Only the seal shows it"}>
              <p>
                {result.seal_still_there
                  ? "These are the same words as before."
                  : "Nothing follows the newest line yet, so the log alone cannot show this. But the seal is another one now: whoever photographed it sees it. That is why the seal stands on this page."}
              </p>
            </Verdict>
          )}
        </form>
      </div>
    </section>
  );
}

function Rules({ token, categories }: { token: string; categories: Category[] }) {
  const [sure, setSure] = useState<number | null>(null);
  const [type, setType] = useState("");
  const [result, setResult] = useState<Replay | null>(null);
  const [failed, setFailed] = useState(false);
  const newest = useRef(0);

  useEffect(() => {
    // A moved slider asks once it rests, and only the newest answer counts.
    const mine = ++newest.current;
    const timer = window.setTimeout(() => {
      api.tryOtherRules(token, { sure_from: sure, person_first: type }).then(
        (answer) => { if (mine === newest.current) { setResult(answer); setFailed(false); } },
        () => { if (mine === newest.current) setFailed(true); }
      );
    }, 200);
    return () => window.clearTimeout(timer);
  }, [token, sure, type]);

  if (!result) return failed ? <LoadFailed what="The rules" onRetry={() => setSure((now) => (now === null ? 85 : null))} /> : null;
  const limit = sure ?? result.sure_from_today;
  const touched = limit !== result.sure_from_today || !!type;
  return (
    <section className="space-y-4" aria-labelledby="rules">
      <div>
        <h2 id="rules" className="section-title">3. Change a rule</h2>
        <p className="prose-line mt-1 text-sm text-slate-600">
          The AI suggests, fixed rules decide. Here the rules (version {result.rules_version}) are asked again about every saved case, with
          what the sealed log says about it.
        </p>
      </div>
      <Verdict good={result.different.length === 0} title={`${result.same} of ${result.cases} decisions come out the same again`}>
        {result.different.length > 0 && (
          <p>The others were made with other rules: {result.different.slice(0, 5).map((row) => row.grievance_id).join(", ")}{result.different.length > 5 && " and more"}.</p>
        )}
      </Verdict>
      <div className="panel grid gap-6 p-5 sm:grid-cols-2">
        <label className="label">
          Without an officer only if the AI is at least {limit}% sure (today {result.sure_from_today}%)
          <input type="range" min={0} max={100} value={limit} onChange={(e) => setSure(Number(e.target.value))} className="mt-3 h-11 w-full" />
        </label>
        <label className="label">
          A person must see this type first
          <select className="field mt-1 w-full" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">No other type than today</option>
            {categories.filter((c) => !c.sensitive).map((c) => <option key={c.category_id} value={c.category_id}>{c.subcategory}</option>)}
          </select>
        </label>
      </div>
      {failed && <p role="alert" className="text-sm">The last change could not be tried. Please try again.</p>}
      <div className="panel @container text-sm">
        <p className="px-5 py-4 font-semibold" role="status">
          {touched
            ? `With this change ${result.changed.length} of ${result.cases} cases would be decided differently.`
            : "Move the limit or choose a type, and the decisions follow."}{" "}
          {result.protected > 0 && result.protected_released === 0 && (result.protected === 1 ? "The protected case still waits for a person." : `All ${result.protected} protected cases still wait for a person.`)}
          {result.protected_released > 0 && `${result.protected_released} protected cases would not wait for a person any more!`}
        </p>
        {result.changed.length > 0 && (
          <ul className="max-h-96 divide-y divide-slate-200 overflow-y-auto border-t border-slate-200">
            {result.changed.map((row) => (
              <li key={row.grievance_id} className="record">
                <div>
                  <a href={`#/case/${row.grievance_id}`} className="record-link">{row.grievance_id}</a>
                  <span className="block text-xs text-slate-600">{row.problem}</span>
                </div>
                <p>Today: {say(row.before)}. <strong>Then: {say(row.after)}.</strong></p>
                <p className="text-xs text-slate-600">The AI was {row.sure}% sure</p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
