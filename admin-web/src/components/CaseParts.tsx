import { useEffect, useState } from "react";
import { api, type AuditLogEntry, type CaseBrief, type Detail, type FieldWorker, type FullTicketDossier, type Grievance } from "../lib/api";
import { AI_LABEL, formatDelivery, isDone, formatTime } from "../lib/plainEnglish";

const FIXED_RULES = "fixed rules";

/** The whole case in short answers, so that nobody has to read a long text first. */
export function InShort({
  brief,
  mapLink,
  asked,
  onAsk,
}: {
  brief: CaseBrief;
  mapLink: string | null;
  asked: Array<{ question: string; answer: string }>;
  /** Absent when nobody may ask this citizen. */
  onAsk?: () => void;
}) {
  const all: Array<[string, string]> = [
    ["What happened", brief.what],
    ["Where", brief.where],
    ["Since when", brief.since],
    ["Who is affected", brief.affected],
    ["Danger", brief.danger],
  ];
  // What nobody told is one line, not a row of its own.
  const told = ([, value]: [string, string]) => !/^not told/i.test(value);
  const rows = all.filter(told);
  const unknown = [...new Set([...all.filter((row) => !told(row)).map(([name]) => name.toLowerCase()), ...brief.missing])];
  return (
    <section className="panel p-6" aria-labelledby="short-title">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="short-title" className="section-title">
          In short
        </h2>
        <p className="text-xs text-slate-600">
          {brief.by === FIXED_RULES ? "Filled in by fixed rules" : `${AI_LABEL} · ${brief.by}`}
        </p>
      </div>
      <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[8rem_minmax(0,1fr)]">
        {rows.map(([name, value]) => (
          <div key={name} className="contents">
            <dt className="font-semibold text-slate-600 max-sm:-mb-2">{name}</dt>
            <dd className="prose-line">
              {value}
              {name === "Where" && mapLink && (
                <a
                  href={mapLink}
                  target="_blank"
                  rel="noreferrer"
                  className="block w-fit font-semibold underline underline-offset-4"
                >
                  Open in Google Maps
                </a>
              )}
            </dd>
          </div>
        ))}
      </dl>
      {unknown.length > 0 && (
        <p className="mt-3 text-sm text-slate-600">
          Not told: {unknown.join(", ")}.
          {onAsk && (
            <button type="button" className="ml-2 min-h-8 font-semibold text-slate-900 underline underline-offset-4" onClick={onAsk}>
              Ask the citizen
            </button>
          )}
        </p>
      )}
      <p className="mt-4 rounded-lg bg-brand-50 p-4 text-sm">
        <strong className="font-semibold">First step: </strong>
        {brief.first_step}
      </p>
      {asked.map(({ question, answer }) => (
        <p key={question} className="mt-4 text-sm">
          <span className="block text-slate-600">The app asked: {question}</span>
          <span className="block">The citizen said: {answer}</span>
        </p>
      ))}
    </section>
  );
}

/** The model behind a step, or the fixed rules. How sure it was is part of its sentence, or stands here. */
function workedWith({ model_name: model, confidence_score: sure, decision_summary: says }: AuditLogEntry): string {
  if (!model || /^(fixed rules|deterministic|word and place)/.test(model)) return "Fixed rules";
  return `Model ${model}${sure != null && !says.includes("%") ? ` · ${Math.round(sure * 100)}% sure` : ""}`;
}

/** What every AI step did, in its own words, from the log of the case. */
export function AgentTalk({ entries }: { entries: AuditLogEntry[] }) {
  if (entries.length === 0) return <p className="text-slate-600">No AI step is recorded for this case.</p>;
  return (
    <ol>
      {entries.map((entry, i) => (
        <li key={entry.id} className="grid grid-cols-[1.75rem_minmax(0,1fr)] gap-x-4">
          <span className="flex flex-col items-center" aria-hidden="true">
            <span className="grid size-7 place-items-center rounded-full bg-brand-100 text-xs font-semibold tabular-nums text-brand-800">{i + 1}</span>
            {i < entries.length - 1 && <span className="w-px flex-1 bg-brand-200" />}
          </span>
          <div className="pb-5">
            <p className="font-semibold leading-7">{entry.agent_or_user_name}</p>
            <p className="prose-line">{entry.decision_summary}</p>
            <p className="mt-0.5 text-xs text-slate-600">{[workedWith(entry), formatTime(entry.created_at)].join(" · ")}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

const EMAILS = [
  { id: "work_order", label: "Work order" },
  { id: "reminder", label: "Reminder, the case is late" },
  { id: "question", label: "Question about a missing detail" },
] as const;

/** Gmail and WhatsApp open in a new tab with everything filled in. The officer presses Send there. */
export function WriteOutside({
  token,
  grievance,
  dossier,
  mayOrder,
  mayContact,
  notify,
  onOpened,
}: {
  token: string;
  grievance: Grievance;
  dossier: FullTicketDossier;
  mayOrder: boolean;
  mayContact: boolean;
  notify: (text: string) => void;
  onOpened: () => void;
}) {
  const [kind, setKind] = useState<(typeof EMAILS)[number]["id"]>("work_order");
  const [to, setTo] = useState(dossier.work_order_email);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** When the browser blocks the new tab, the link stays here. */
  const [blocked, setBlocked] = useState<{ program: string; url: string } | null>(null);
  const whatsApp = mayContact && dossier.contact.whatsapp;
  if (!mayOrder && !whatsApp) return null;

  const open = async (program: "Gmail" | "WhatsApp", link: () => Promise<{ url: string }>) => {
    // The tab has to open during the click; a browser blocks one that opens later.
    const tab = window.open("", "_blank");
    if (tab) tab.opener = null;
    setBusy(true);
    setError(null);
    setBlocked(null);
    try {
      const { url } = await link();
      if (tab) tab.location.href = url;
      else setBlocked({ program, url });
      notify(`Opened in ${program}. Press Send there. The dashboard cannot see whether it was sent.`);
      onOpened();
    } catch (err) {
      tab?.close();
      setError(err instanceof Error ? err.message : `${program} did not open. Please try again.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      {mayOrder && (
        <>
          <select aria-label="Kind of email" className="field" value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
            {EMAILS.map((email) => (
              <option key={email.id} value={email.id}>
                {email.label}
              </option>
            ))}
          </select>
          <input
            aria-label="Email address of the department"
            type="email"
            className="field"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            placeholder="Email address of the department"
          />
          <button
            type="button"
            className="btn w-full"
            disabled={busy || !to.trim()}
            onClick={() => void open("Gmail", () => api.openInGmail(token, grievance.grievance_id, { kind, to: to.trim() }))}
          >
            Open in Gmail
          </button>
        </>
      )}
      {whatsApp && (
        <button
          type="button"
          className="btn w-full"
          disabled={busy}
          onClick={() => void open("WhatsApp", () => api.openInWhatsApp(token, grievance.grievance_id))}
        >
          Send on WhatsApp
        </button>
      )}
      {whatsApp && <p className="text-xs text-slate-600">To the citizen {dossier.contact.masked_phone}, in their language.</p>}
      {blocked && (
        <p className="text-sm">
          Your browser blocked the new tab.{" "}
          <a href={blocked.url} target="_blank" rel="noreferrer" className="font-semibold underline underline-offset-4">
            Open {blocked.program}
          </a>
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error}
        </p>
      )}
    </div>
  );
}

const QUESTIONS: Record<Detail, string> = { place: "Where exactly is it?", since: "Since when is it like this?" };

/** Ask in the app, call with the computer voice, or write an SMS. The server decides who may be contacted. */
export function ContactCitizen({
  token,
  dossier,
  mayContact,
  notify,
  onDone,
}: {
  token: string;
  dossier: FullTicketDossier;
  mayContact: boolean;
  notify: (text: string) => void;
  onDone: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const { grievance: g, contact } = dossier;

  if (g.identity_hiding || g.sensitive) {
    return (
      <p className="prose-line">
        Calls and messages are turned off for this case. Someone at home could see a notification or answer a shared phone.
        The citizen can read updates privately in the app.
      </p>
    );
  }
  if (!mayContact) return <p className="prose-line">Your login cannot contact citizens.</p>;

  const act = async (work: () => Promise<string>) => {
    setBusy(true);
    setError(null);
    try {
      notify(await work());
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  const ask = (about: Detail) =>
    act(async () => {
      await api.askCitizen(token, g.grievance_id, about);
      return "The question stands in the citizen's app now.";
    });
  const call = () =>
    act(async () => {
      const { status, words } = await api.callCitizen(token, g.grievance_id);
      setSaid(words);
      return status === "SIMULATED_SENT" ? "Test mode: nobody was called." : "The phone of the citizen rings now.";
    });
  const sendSms = () =>
    act(async () => {
      const sent = await api.sendCitizenOutreach(token, g.grievance_id, { channels: ["sms"], custom_message: note.trim() || undefined });
      setNote("");
      if (sent.already_sent) return "This SMS was already sent a moment ago.";
      return sent.dispatched.map((message) => `SMS: ${formatDelivery(message.status)}`).join(". ");
    });

  const question = g.case_notes?.question;
  return (
    <div className="space-y-6">
      {!isDone(g) && g.vault_id && (
        <div>
          <h3 className="font-semibold">Ask in the app</h3>
          <p className="prose-line text-slate-600">
            {question ? `Asked: ${QUESTIONS[question]} No answer yet.` : "The question appears in the citizen's chat, in their language."}
          </p>
          {!question && (
            <div className="mt-2 flex flex-wrap gap-3">
              {(Object.keys(QUESTIONS) as Detail[]).map((about) => (
                <button key={about} type="button" className="btn" disabled={busy} onClick={() => void ask(about)}>
                  {QUESTIONS[about]}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
      {contact.checked ? (
        <>
          <div>
            <h3 className="font-semibold">Phone call</h3>
            <p className="prose-line text-slate-600">
              A computer voice tells the newest change in the citizen's language and asks one question. The answer is saved here.
            </p>
            <button type="button" className="btn mt-2" disabled={busy} onClick={() => void call()}>
              Call with the update
            </button>
            {said && <p className="prose-line mt-3 whitespace-pre-line rounded-lg bg-slate-100 p-4">{said}</p>}
          </div>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void sendSms();
            }}
          >
            <label htmlFor="citizen-note" className="font-semibold">
              SMS
            </label>
            <input
              id="citizen-note"
              className="field mt-1"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Your own words (optional). Without them: the status of the case"
            />
            <button type="submit" className="btn mt-2" disabled={busy}>
              Send the SMS
            </button>
          </form>
        </>
      ) : (
        <p className="prose-line text-slate-600">
          {contact.masked_phone
            ? "The citizen typed this number but did not confirm it with a code, so nobody calls or writes to it. The updates are in the app."
            : "The citizen gave no number. The updates are in the app."}
        </p>
      )}
      {error && (
        <p role="alert" className="text-rose-700">
          {error}
        </p>
      )}
    </div>
  );
}

/** Give the case to one person of the department, see how far the work is, or take it back. */
export function FieldWork({
  token,
  grievance,
  open,
  busy,
  run,
}: {
  token: string;
  grievance: Grievance;
  open: boolean;
  busy: boolean;
  run: (change: () => Promise<Grievance>, done: string) => Promise<boolean>;
}) {
  const [team, setTeam] = useState<FieldWorker[]>([]);
  const [person, setPerson] = useState("");
  const [order, setOrder] = useState("");
  const { grievance_id, department_id, field } = grievance;

  useEffect(() => {
    if (!open) return;
    let active = true;
    api
      .getFieldWorkers(token, department_id)
      .then((people) => active && setTeam(people))
      .catch(() => active && setTeam([]));
    return () => {
      active = false;
    };
  }, [token, department_id, open]);

  if (!open && !field) return null;
  if (!field && team.length === 0) return <p className="px-5 py-4 text-sm text-slate-600 sm:px-6">This department has no field worker with a login yet.</p>;
  return (
    <div className="space-y-3 p-6 text-sm">
      <h3 className="text-base font-semibold">Field worker</h3>
      {field ? (
        <>
          <p>
            <strong className="font-semibold">{field.name}</strong>{" "}
            {field.state === "done"
              ? `says that the work is done${field.done_at ? `, ${formatTime(field.done_at)}` : ""}.`
              : field.state === "started"
                ? `started${field.started_at ? ` on ${formatTime(field.started_at)}` : ""}.`
                : "has not started yet."}
          </p>
          {field.note && <p className="rounded-lg bg-brand-50 p-3">{field.note}</p>}
          {field.instruction && <p className="text-slate-600">Your order: {field.instruction}</p>}
          {open && (
            <button
              type="button"
              className="btn w-full"
              disabled={busy}
              onClick={() => void run(() => api.giveToFieldWorker(token, grievance_id, null), `Taken back from ${field.name}.`)}
            >
              Take the work back
            </button>
          )}
        </>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            void run(
              () => api.giveToFieldWorker(token, grievance_id, person, order.trim()),
              `Given to ${team.find((t) => t.officer_id === person)?.full_name}.`
            ).then((saved) => saved && setOrder(""));
          }}
        >
          <select aria-label="Field worker" className="field" value={person} onChange={(e) => setPerson(e.target.value)}>
            <option value="">Choose a person</option>
            {team.map((t) => (
              <option key={t.officer_id} value={t.officer_id}>
                {t.full_name} ({t.open_cases} open)
              </option>
            ))}
          </select>
          <input
            aria-label="Order for the field worker"
            className="field"
            maxLength={500}
            value={order}
            onChange={(e) => setOrder(e.target.value)}
            placeholder="What should they do? (optional)"
          />
          <button type="submit" className="btn w-full" disabled={busy || !person}>
            Give the work
          </button>
        </form>
      )}
    </div>
  );
}
