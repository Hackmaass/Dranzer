import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Segments } from "./Segments";
import type { Department, Grievance, Officer } from "../lib/api";
import {
  extensions,
  messageOf,
  type BlockedOrder,
  type CaseRules,
  type PhotoDecision,
  type PhotoReview,
  type Silence,
  type TaskPlan,
  type Timeline,
} from "../lib/extensions";
import { formatDay, formatTime, isDone } from "../lib/plainEnglish";
import { CaseTasks } from "./CaseTasks";
import { Part } from "./ui";

interface Loaded {
  timeline: Timeline | null;
  rules: CaseRules | null;
  tasks: TaskPlan | null;
  photo: PhotoReview | null;
  silence: Awaited<ReturnType<typeof extensions.silence>> | null;
  blocked: BlockedOrder[] | null;
}

export type CaseTab = "complaint" | "work" | "citizen" | "why";

interface Parts {
  work: ReactNode;
  citizen: ReactNode;
  why: ReactNode;
  /** For the row of steps at the top. Null while it loads. */
  timeline: Timeline | null;
  tasks: TaskPlan | null;
  /** The active rules ask for a photo before and after this repair. */
  photosAsked: boolean;
  /** What needs somebody, and under which tab it is. */
  needs: Array<{ tab: CaseTab; what: string }>;
}

/** What the extensions know about one case, sorted by the tabs of its page. A part that has nothing to say is not there. */
export function CaseExtensions({
  token,
  grievance: g,
  officer,
  departments,
  notify,
  onChanged,
  children,
}: {
  token: string;
  grievance: Grievance;
  officer: Officer;
  departments: Department[];
  notify: (text: string) => void;
  onChanged: () => Promise<void>;
  children: (parts: Parts) => ReactNode;
}) {
  const [data, setData] = useState<Loaded | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const gid = g.grievance_id;
    const orNull = <T,>(work: Promise<T>) => work.catch(() => null);
    void Promise.all([
      orNull(extensions.timeline(token, gid)),
      orNull(extensions.caseRules(token, gid)),
      orNull(extensions.tasks(token, gid)),
      orNull(extensions.photoReview(token, gid)),
      orNull(extensions.silence(token, gid)),
      orNull(extensions.blocked(token, gid)),
    ]).then(([timeline, rules, tasks, photo, silence, blocked]) => {
      if (active) setData({ timeline, rules, tasks, photo, silence, blocked });
    });
    return () => {
      active = false;
    };
  }, [token, g.grievance_id, g.updated_at, attempt]);

  if (!data) {
    const wait = <div className="skeleton h-10" role="status" aria-label="Loading more about this case" />;
    return children({ work: wait, citizen: null, why: null, timeline: null, tasks: null, photosAsked: false, needs: [] });
  }
  const { timeline, rules, tasks, photo, silence, blocked } = data;
  const missing = Object.keys(rules?.missing ?? {}).length;
  /** Read this part again, and the case around it. What is on the screen stays until the answer is here. */
  const changed = async () => {
    setAttempt((n) => n + 1);
    await onChanged();
  };
  const doubt = !!photo?.pair && !photo.decision && photo.verdict !== "plausible";

  const open = !isDone(g);
  const shared = tasks && (tasks.state === "proposed" || tasks.can_be_resolved === false) && open;
  return children({
    timeline,
    tasks,
    photosAsked: rules?.evidence_mode === "before_after",
    needs: [
      ...(doubt ? [{ tab: "work" as const, what: "Is the repair photo real?" }] : []),
      ...(shared ? [{ tab: "work" as const, what: "Work of several offices" }] : []),
      ...(timeline?.needs_person && open ? [{ tab: "work" as const, what: "A person has to step in" }] : []),
      ...(silence?.waiting && silence.escalated_for_person ? [{ tab: "citizen" as const, what: "Try to reach the citizen" }] : []),
    ],
    work: (
      <>
      {Object.values(data).includes(null) && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 mt-6 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <span>A part of this case could not be loaded.</span>
          <button type="button" className="btn" onClick={() => setAttempt((n) => n + 1)}>Try again</button>
        </div>
      )}

      {photo?.pair && (
        <Part id="photo-review" title="Is the repair photo real?" note={photo.decision ? DECIDED[photo.decision.decision] : VERDICT[photo.verdict]}>
          <PhotoCheck token={token} gid={g.grievance_id} review={photo} officer={officer} onDone={async (text) => {
            notify(text);
            await changed();
          }} />
        </Part>
      )}

      {tasks && (tasks.state !== "none" || (!isDone(g) && officer.may.includes("move"))) && (
        <Part
          id="tasks"
          title="Work of several offices"
          note={tasks.state === "proposed" ? "Suggested, not started" : tasks.tasks.length ? `${tasks.tasks.filter((t) => t.status === "done").length} of ${tasks.tasks.length} done` : "Not shared"}
        >
          <CaseTasks token={token} grievanceId={g.grievance_id} officer={officer} departments={departments} hideIdentity={g.identity_hiding} appealed={(g.dispute_count ?? 0) > 0 && !isDone(g)} version={tasks} notify={notify} onChanged={() => void changed()} />
        </Part>
      )}

      {timeline && (
        <Part id="escalation" title="Who has it, and until when" note={timeline.needs_person && !isDone(g) ? "A person has to step in" : timeline.level > 0 ? `Passed up to the ${timeline.owner.title}` : timeline.owner.title}>
          <Escalation timeline={timeline} />
        </Part>
      )}
      </>
    ),
    citizen: (
      <>
      {silence?.waiting && (
        <Part id="silence" title="Waiting for the citizen" note={remindersSent(silence.reminders.length)}>
          <Waiting silence={silence} />
        </Part>
      )}
      </>
    ),
    why: (
      <>
      {rules && (rules.steps.length > 0 || missing > 0 || Object.keys(rules.answers).length > 0) && (
        <Part id="rules" title="Changed rules and details" note={missing ? `${missing} missing` : `Rules ${rules.version}`}>
          <Rules token={token} gid={g.grievance_id} rules={rules} departments={departments} />
        </Part>
      )}

      {!!blocked?.length && (
        <Part id="blocked" title="Orders to the AI that were blocked" note={String(blocked.length)}>
          <p className="mb-3">Somebody wrote an order to the AI into a text, a voice message or a photo. It was not followed, and the complaint was kept.</p>
          <Blocked rows={blocked} />
        </Part>
      )}
      </>
    ),
  });
}

const VERDICT = { plausible: "Nothing suspicious", needs_review: "In doubt, please decide", more_evidence: "Not enough to be sure" };
const DECIDED: Record<PhotoDecision, string> = { accept: "Accepted", reject: "Refused", request_more: "New photo asked for" };

function PhotoCheck({ token, gid, review, officer, onDone }: { token: string; gid: string; review: PhotoReview; officer: Officer; onDone: (text: string) => Promise<void> }) {
  const [choice, setChoice] = useState<PhotoDecision | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const decide = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get("reason")).trim();
    if (!choice) return;
    setBusy(true);
    setError("");
    try {
      await extensions.decidePhoto(token, gid, review.pair!, choice, reason);
      await onDone("Your decision about the photo was saved.");
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };
  // A desk does not clear its own doubtful photo. The server refuses it as well.
  const choices = (["accept", "request_more", "reject"] as const).filter((name) => name !== "accept" || review.verdict === "plausible" || officer.may.includes("supervise"));
  return (
    <div className="space-y-4">
      {([["Suspicious", review.suspicious], ["Not certain", review.uncertain], ["Fits", review.matched]] as const).map(([title, lines]) =>
        lines.length ? (
          <div key={title}>
            <h3 className="font-semibold">{title}</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5">{lines.map((line) => <li key={line}>{line}</li>)}</ul>
          </div>
        ) : null
      )}
      {review.decision ? (
        <p><strong className="font-semibold">{DECIDED[review.decision.decision]}.</strong> {review.decision.reason}</p>
      ) : officer.may.includes("resolve") ? (
        <form className="space-y-3" onSubmit={(event) => void decide(event)}>
          <Segments role="group" aria-label="Your decision about the photo">
            {choices.map((name) => (
              <button key={name} type="button" className="choice" aria-pressed={choice === name} onClick={() => setChoice(name)}>
                {{ accept: "Accept it", request_more: "Ask for a new photo", reject: "Refuse it" }[name]}
              </button>
            ))}
          </Segments>
          <label className="block">
            <span className="label">Why?</span>
            <input name="reason" className="field" required minLength={3} maxLength={500} />
          </label>
          <button type="submit" className="btn" disabled={busy || !choice}>{busy ? "Saving" : "Save the decision"}</button>
          {error && <p role="alert" className="text-rose-700">{error}</p>}
        </form>
      ) : null}
    </div>
  );
}

const who = (owner?: { title: string; department: string | null }) => [owner?.title, owner?.department].filter(Boolean).join(", ");

function Escalation({ timeline }: { timeline: Timeline }) {
  const days = Math.floor(timeline.age_hours / 24);
  const steps = timeline.items.filter((item) => item.kind !== "decision");
  return (
    <div className="space-y-4">
      {timeline.needs_person && <p className="rounded-lg bg-amber-50 p-4 text-amber-900">{timeline.needs_person.reason}</p>}
      <p>
        {who(timeline.owner)} has to finish it by <strong className="font-semibold">{formatTime(timeline.due_at)}</strong>.
        {timeline.original_due_at !== timeline.due_at && ` The first deadline was ${formatTime(timeline.original_due_at)}.`}
        {` The complaint is ${days < 1 ? "less than a day" : days === 1 ? "1 day" : `${days} days`} old.`}
      </p>
      <ol className="space-y-3 border-l-2 border-slate-300 pl-4">
        {steps.map((item, n) => (
          <li key={`${item.at}-${n}`}>
            <p className="text-slate-600">{formatTime(item.at)}</p>
            {item.kind === "filed" && <p>Filed. Due {formatTime(item.due_at!)}.</p>}
            {item.kind === "proof" && <p className="prose-line">{item.text}</p>}
            {item.kind === "warning" && <p className="prose-line">{item.reason}</p>}
            {item.kind === "needs_person" && <p className="font-semibold">A person has to step in: {item.reason}</p>}
            {item.kind === "escalation" && (
              <>
                <p className="font-semibold">From {who(item.from)} to {who(item.owner)}</p>
                <p className="prose-line">{item.reason} The deadline moved from {formatTime(item.old_due_at!)} to {formatTime(item.due_at!)}.</p>
              </>
            )}
          </li>
        ))}
      </ol>
      <p className="text-slate-600">Every single decision is under History.</p>
    </div>
  );
}

export const remindersSent = (n: number) => (n === 0 ? "no reminder yet" : n === 1 ? "1 reminder" : `${n} reminders`);
export const waitsFor = (question: string) => (question === "fixed" ? "Is it fixed?" : "One detail is missing.");

function Waiting({ silence }: { silence: Silence }) {
  return (
    <div className="space-y-3">
      <p>
        Asked {formatTime(silence.waiting_since)}: {silence.prompt || waitsFor(silence.question)}{" "}
        {silence.stopped ? "Both reminders were sent, so no more will follow." : silence.next?.at ? `The next reminder goes out on ${formatTime(silence.next.at)}${silence.next.what === "reminder_and_person" ? ", and a person hears about it too" : ""}.` : "The app reminds after 24 and 72 hours."} The case is never closed because nobody answered.
      </p>
      {silence.escalated_for_person && <p className="rounded-lg bg-amber-50 p-4 text-amber-900">It is urgent or protected, so a person should try to reach the citizen.</p>}
      <ul className="space-y-2">
        {silence.reminders.map((r) => <li key={r.number}><span className="text-slate-600">{formatTime(r.sent_at)}: </span>{r.text}</li>)}
      </ul>
    </div>
  );
}

const plainName = (field: string) => field.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const plainAnswer = (value: unknown) => (value === true ? "Yes" : value === false ? "No" : String(value));

function Rules({ token, gid, rules: first, departments }: { token: string; gid: string; rules: CaseRules; departments: Department[] }) {
  const [shown, setShown] = useState<CaseRules | null>(null);
  const [error, setError] = useState("");
  const rules = shown ?? first;
  const office = (id: string) => departments.find((d) => d.department_id === id)?.department_name ?? id;
  return (
    <div className="space-y-4">
      {rules.steps.map((step) => (
        <div key={step.at}>
          <p className="text-slate-600">{formatTime(step.at)}, rules {step.version}</p>
          <ul className="list-disc pl-5">
            {step.department[0] !== step.department[1] && <li>From {office(step.department[0])} to {office(step.department[1])}</li>}
            {step.due_at[0] !== step.due_at[1] && <li>Deadline from {formatDay(step.due_at[0])} to {formatDay(step.due_at[1])}</li>}
            {step.review_added && <li>An officer has to check it now</li>}
            {step.protected && <li>It is protected now</li>}
          </ul>
        </div>
      ))}
      {Object.keys(rules.missing).length > 0 && (
        <div>
          <h3 className="font-semibold">Still missing</h3>
          <ul className="mt-1 list-disc pl-5">
            {Object.entries(rules.missing).map(([name, item]) => <li key={name}>{item.question}</li>)}
          </ul>
          <p className="mt-1 text-slate-600">The app asks the citizen for one after the other.</p>
        </div>
      )}
      {Object.keys(rules.answers).length > 0 && (
        <div>
          <h3 className="font-semibold">What the citizen told</h3>
          <dl className="mt-1 space-y-1">
            {Object.entries(rules.answers).map(([name, value]) => (
              <div key={name}><dt className="inline text-slate-600">{plainName(name)}: </dt><dd className="inline">{plainAnswer(value)}</dd></div>
            ))}
          </dl>
          {rules.protected && !shown && (
            <button type="button" className="btn mt-3" onClick={() => extensions.caseRules(token, gid, true).then(setShown, (err) => setError(messageOf(err)))}>
              Show the private answers (this is logged)
            </button>
          )}
          {error && <p role="alert" className="mt-2 text-rose-700">{error}</p>}
        </div>
      )}
    </div>
  );
}

/** Without the words themselves: they are not repeated anywhere. */
export function Blocked({ rows, withCase = false }: { rows: BlockedOrder[]; withCase?: boolean }) {
  return (
    <ul className="space-y-4">
      {rows.map((row, n) => (
        <li key={`${row.at}-${n}`}>
          <p className="text-slate-600">
            {formatTime(row.at)}, {row.source_title}
            {withCase && row.grievance_id && <>, <a href={`#/case/${row.grievance_id}`} className="record-link">{row.grievance_id}</a></>}
          </p>
          {row.found.map((item) => (
            <p key={item.rule} className="prose-line"><strong className="font-semibold">{item.asked}</strong> {item.blocked}</p>
          ))}
        </li>
      ))}
    </ul>
  );
}
