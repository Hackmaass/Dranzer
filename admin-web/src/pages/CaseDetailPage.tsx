import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type ReactNode } from "react";
import { AuthenticatedMediaImage } from "../components/AuthenticatedMediaImage";
import { AgentTalk, FieldWork, InShort, WriteOutside } from "../components/CaseParts";
import { PageSkeleton, priorityLabel } from "../components/ui";
import { api, type Category, type Department, type FullTicketDossier, type Grievance, type May, type Officer } from "../lib/api";
import { AI_LABEL, buildTeamDirectory, explainPolicyInPlainEnglish, formatChannel, formatDelivery, formatLanguagePlain, formatStatusBadge, formatTimeLeft, isDone, lateAlert, maybeNoComplaint, moodOf, whyHeld } from "../lib/plainEnglish";

interface CaseDetailPageProps {
  grievanceId: string;
  token: string;
  officer: Officer;
  categories: Category[];
  departments: Department[];
  /** When the complaints list last saw this case change. */
  listedAt?: string;
  notify: (text: string, undo?: () => void) => void;
  onBack: () => void;
  onTicketUpdated: (updated: Grievance) => void;
  onSelectTicketId: (id: string) => void;
}

type OutreachChannel = "sms" | "voice_call";

const CHANNELS: Array<{ id: OutreachChannel; label: string }> = [
  { id: "sms", label: "SMS" },
  { id: "voice_call", label: "Phone call" },
];

const DELIVERY: Record<string, string> = {
  SIMULATED_SENT: "Simulated, nothing left this server",
  HELD_FOR_OFFICER: "Held until an officer starts the work",
  PENDING: "Sending",
  DELIVERED: "Delivered to the department",
  FAILED: "Could not be delivered",
  COMPLETED: "Department reported it done",
  LIVE_SENT: "Sent",
  WITHHELD_SAFETY_LOCK: "Not sent, to protect the citizen",
  SKIPPED_ANONYMOUS: "Not sent, anonymous complaint",
  SKIPPED_NO_EMAIL: "Not sent, no email address",
};
const delivery = (status: string) => DELIVERY[status] ?? formatDelivery(status);
const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** What the role has to be allowed to do for each new status. The server has the same list. */
const NEEDS: Record<string, May> = { "In Progress": "start", Escalated: "start", Resolved: "resolve", "In Review": "sort" };

/** The one next step for a case in this state. */
function nextStep(status: string): { label: string; status: string; needsAnswer: boolean } | null {
  switch (status) {
    case "Submitted":
    case "In Review":
    case "Escalated":
      return { label: "Start work", status: "In Progress", needsAnswer: false };
    case "Disputed":
      return { label: "Restart work", status: "In Progress", needsAnswer: false };
    case "In Progress":
      return { label: "Mark as fixed", status: "Resolved", needsAnswer: true };
    default:
      return null;
  }
}

function Disclosure({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <details className="disclosure">
      <summary>
        <span>
          {title}
          {note && <span className="ml-2 text-sm font-normal text-slate-600">{note}</span>}
        </span>
      </summary>
      <div className="px-6 pb-6 text-sm">{children}</div>
    </details>
  );
}

export function CaseDetailPage({
  grievanceId,
  token,
  officer: me,
  categories,
  departments,
  listedAt,
  notify,
  onBack,
  onTicketUpdated,
  onSelectTicketId,
}: CaseDetailPageProps) {
  const [dossier, setDossier] = useState<FullTicketDossier | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [answer, setAnswer] = useState("");
  const [otherStatus, setOtherStatus] = useState("");
  const [photoId, setPhotoId] = useState<string | null>(null);
  const [deptId, setDeptId] = useState("");
  const [officer, setOfficer] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [reason, setReason] = useState("");
  const [channels, setChannels] = useState<OutreachChannel[]>(["sms"]);
  const [note, setNote] = useState("");
  const [script, setScript] = useState<{ text: string; audio: string | null } | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.getFullDossier(token, grievanceId);
      setDossier(data);
      setDeptId(data.grievance.department_id);
      setOfficer(data.grievance.assigned_officer);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "This case could not be loaded.");
    }
  }, [token, grievanceId]);

  useEffect(() => {
    void load();
  }, [load]);

  // Somebody else changed the case, for example the citizen reopened it. Anything half-written stays.
  const shown = useRef<Grievance | null>(null);
  shown.current = dossier?.grievance ?? null;
  useEffect(() => {
    const before = shown.current;
    if (!before || !listedAt || new Date(listedAt) <= new Date(before.updated_at)) return;
    let active = true;
    api
      .getFullDossier(token, grievanceId)
      .then((data) => {
        if (!active) return;
        setDossier(data);
        setDeptId((d) => (d === before.department_id ? data.grievance.department_id : d));
        setOfficer((o) => (o === before.assigned_officer ? data.grievance.assigned_officer : o));
      })
      .catch(() => {}); // The case on screen stays; saving it again reports the conflict.
    return () => {
      active = false;
    };
  }, [listedAt, token, grievanceId]);

  useEffect(
    () => () => {
      if (script?.audio) URL.revokeObjectURL(script.audio);
    },
    [script]
  );

  const teams = useMemo(() => buildTeamDirectory(departments, categories, []), [departments, categories]);
  const officers = useMemo(() => {
    const list = teams.find((t) => t.department.department_id === deptId)?.suggestedOfficers ?? [];
    return officer && !list.includes(officer) ? [officer, ...list] : list;
  }, [teams, deptId, officer]);

  if (loadError) {
    return (
      <div className="space-y-4">
        <h1 className="page-title">Case not available</h1>
        <p className="text-sm text-slate-600">{loadError}</p>
        <div className="flex gap-3">
          <button type="button" className="btn btn-primary" onClick={() => void load()}>
            Try again
          </button>
          <button type="button" className="btn" onClick={onBack}>
            Back to complaints
          </button>
        </div>
      </div>
    );
  }
  if (!dossier) return <PageSkeleton />;

  const { grievance: g, category: cat, department: dept, vault_summary: vault, category_historical_stats: stats } = dossier;
  const badge = formatStatusBadge(g.status);
  const time = formatTimeLeft(g);
  const may = (word: May) => me.may.includes(word);
  const next = nextStep(g.status);
  const step = next && may(NEEDS[next.status]) ? next : null;
  const late = lateAlert(g);
  const otherStatuses = ["In Review", "In Progress", "Escalated", "Resolved"].filter((s) => s !== g.status && may(NEEDS[s]));
  const critical = time.open && g.priority === "CRITICAL";
  const agentSteps = dossier.audit_logs.filter((entry) => entry.actor === "AI_SYSTEM");
  const isProtected = g.identity_hiding || g.sensitive;

  /** A desk may not open another department's case, so go back to the list and say where it went. */
  const movedAway = (updated: Grievance) => {
    if (!me.department_id || updated.department_id === me.department_id) return false;
    const to = departments.find((d) => d.department_id === updated.department_id)?.department_name ?? "another department";
    notify(`${updated.grievance_id} was sent to ${to}. It is no longer on your list.`);
    onBack();
    return true;
  };

  /** Runs a change, keeps the queue in step, and reports failure where the officer is looking. */
  const run = async (change: () => Promise<Grievance>, done: string) => {
    setBusy(true);
    setFormError(null);
    try {
      const updated = await change();
      onTicketUpdated({ ...updated, anonymized_alias: g.anonymized_alias });
      if (movedAway(updated)) return true;
      notify(done);
      await load();
      return true;
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "That did not save. Please try again.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  const changeStatus = async (status: string, done: string) => {
    if (status === "Resolved" && answer.trim().length < 5) {
      setFormError("Tell the citizen what was done before marking it as fixed.");
      document.getElementById("case-answer")?.focus();
      return;
    }
    const saved = await run(
      () =>
        api.updateStatus(token, g.grievance_id, {
          status,
          resolution_text: answer.trim() || undefined,
          after_attachment_id: photoId || undefined,
        }),
      done
    );
    if (saved) {
      setAnswer("");
      setPhotoId(null);
      setOtherStatus("");
    }
  };

  const assign = async (department: string, person: string, isUndo = false) => {
    const before = { department: g.department_id, person: g.assigned_officer };
    const show = (d: string, p: string) => {
      setDeptId(d);
      setOfficer(p);
      setDossier((current) =>
        current && {
          ...current,
          department: departments.find((x) => x.department_id === d) ?? current.department,
          grievance: { ...current.grievance, department_id: d, assigned_officer: p },
        }
      );
    };
    // Shown at once; put back if the server refuses.
    show(department, person);
    setFormError(null);
    try {
      const updated = await api.assignGrievance(token, g.grievance_id, {
        department_id: department,
        assigned_officer: person,
        reason: isUndo ? "Assignment undone." : "Assigned from the case page.",
      });
      onTicketUpdated({ ...updated, anonymized_alias: g.anonymized_alias });
      if (movedAway(updated)) return;
      notify(
        isUndo ? "Assignment undone." : `Assigned to ${person}.`,
        isUndo ? undefined : () => void assign(before.department, before.person, true)
      );
    } catch (err) {
      show(before.department, before.person);
      setFormError(err instanceof Error ? err.message : "The assignment did not save.");
    }
  };

  const uploadPhoto = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setFormError(null);
    try {
      setPhotoId((await api.uploadMedia(token, file, g.identity_hiding)).attachment_id);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "The photo did not upload.");
    } finally {
      setBusy(false);
    }
  };

  const sendMessage = async () => {
    setBusy(true);
    try {
      const res = await api.sendCitizenOutreach(token, g.grievance_id, {
        channels,
        custom_message: note.trim() || undefined,
      });
      notify(
        res.already_sent
          ? "This update was already sent a moment ago."
          : res.dispatched.map((d) => `${formatChannel(d.channel, d.message_body)}: ${delivery(d.status)}`).join(". ")
      );
      setNote("");
      await load();
    } catch (err) {
      notify(err instanceof Error ? err.message : "The message was not sent.");
    } finally {
      setBusy(false);
    }
  };

  const previewCall = async () => {
    setBusy(true);
    try {
      const preview = await api.getVoicePreview(token, g.grievance_id, note);
      setScript({ text: preview.call_script, audio: null });
      const audio = URL.createObjectURL(await api.synthesizeVoiceAudio(token, { text: preview.call_script }));
      setScript({ text: preview.call_script, audio });
    } catch (err) {
      notify(err instanceof Error ? err.message : "Voice is not available right now.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <button type="button" className="btn btn-quiet -ml-2" onClick={onBack}>
        Back to complaints
      </button>

      <header className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
        <div className="min-w-0">
          <h1 className="page-title">{cat?.subcategory || g.category_id}</h1>
          <p className="mt-1 text-sm text-slate-600">
            {g.broad_location_locality}, {g.broad_location_taluka} · {g.grievance_id} · filed {when(g.created_at)}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <span className={`tag ${badge.className}`}>{badge.label}</span>
            {late && <span className={`tag ${late.className}`}>{late.label}</span>}
            {maybeNoComplaint(g) && <span className="tag bg-amber-50 text-amber-700">Not a complaint?</span>}
            {isProtected && (
              <span className="tag border-slate-300 bg-white text-slate-700">Identity and exact place hidden</span>
            )}
          </div>
        </div>
        <div className="sm:text-right">
          <div className={`text-lg font-semibold tabular-nums ${time.className}`}>{time.text}</div>
          <div className={`text-sm ${critical ? "text-rose-700" : "text-slate-600"}`}>{priorityLabel(g.priority)}</div>
        </div>
      </header>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-6">
          {maybeNoComplaint(g) && (
            <p className="rounded-xl bg-amber-50 p-6 text-sm text-amber-900">
              <strong className="font-semibold">Not a complaint? </strong>
              The AI thinks that this may be a joke or a test. It never closes such a message by itself. Please read it and decide.
            </p>
          )}
          {g.case_notes?.brief && (
            <InShort brief={g.case_notes.brief} mapLink={dossier.map_link} asked={g.case_notes.asked ?? []} />
          )}

          <section className="panel p-6" aria-labelledby="complaint-title">
            <h2 id="complaint-title" className="section-title">
              What the citizen said
            </h2>
            <blockquote lang={g.original_language} className="prose-line mt-3 text-base">
              {g.raw_complaint_text}
            </blockquote>
            {g.english_complaint_text !== g.raw_complaint_text && (
              <div className="mt-4 border-t border-slate-200 pt-4">
                <h3 className="text-sm font-semibold text-slate-600">
                  English, translated from {formatLanguagePlain(g.original_language)}
                </h3>
                <p className="prose-line mt-1">{g.english_complaint_text}</p>
              </div>
            )}
            {dossier?.priority_explained && (
              <div className="mt-4 border-t border-slate-200 pt-4">
                <h3 className="text-sm font-semibold text-slate-600">Why this is {priorityLabel(g.priority)}</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {dossier.priority_explained.safety_rule && <li>A safety rule keeps this case at high priority or above.</li>}
                  {dossier.priority_explained.factors.map((f) => (
                    <li key={f.name}>
                      {f.name === "vulnerable_people" ? `Vulnerable people: ${f.reason.charAt(0).toLowerCase()}${f.reason.slice(1)}` : f.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {g.dispute_reason && (
              <div className="mt-4 rounded-lg bg-amber-50 p-4 text-amber-900">
                <h3 className="text-sm font-semibold">
                  Reopened {g.dispute_count === 1 ? "once" : `${g.dispute_count} times`}
                </h3>
                <p className="mt-1">{g.dispute_reason}</p>
              </div>
            )}
            {(g.image_url || g.after_image_url) && (
              <div className="mt-6 grid gap-4 sm:grid-cols-2">
                {(["before", "after"] as const).map((kind) =>
                  (kind === "before" ? g.image_url : g.after_image_url) ? (
                    <figure key={kind}>
                      <AuthenticatedMediaImage
                        token={token}
                        grievanceId={g.grievance_id}
                        kind={kind}
                        mediaVersion={(kind === "before" ? g.before_media_version : g.after_media_version) ?? g.updated_at}
                        alt={kind === "before" ? "Photo sent by the citizen" : "Photo after the repair"}
                        className="h-56 w-full rounded-lg object-cover"
                      />
                      <figcaption className="mt-2 text-sm text-slate-600">
                        {kind === "before" ? "From the citizen" : "After the repair"}
                      </figcaption>
                    </figure>
                  ) : null
                )}
              </div>
            )}
            {(g.ai_image_assessment || g.ai_verification_assessment) && (
              <p className="prose-line mt-3 text-sm text-slate-600">
                {g.ai_verification_assessment || g.ai_image_assessment}
              </p>
            )}
          </section>

          <section className="panel divide-y divide-slate-200" aria-label="More about this case">
            <Disclosure title="How the AI agents worked" note={`${agentSteps.length} steps`}>
              <AgentTalk entries={agentSteps} />
              {g.langfuse_trace_url && (
                <a
                  href={g.langfuse_trace_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-4 inline-block font-semibold text-brand-600 underline underline-offset-4"
                >
                  Open the public trace in Langfuse
                </a>
              )}
            </Disclosure>

            <Disclosure title="AI notes" note={AI_LABEL}>
              <p className="prose-line whitespace-pre-wrap">{g.ai_explanation}</p>
              <p className="mt-3 text-slate-600">
                {Math.round(g.confidence_score * 100)}% sure of the type. Mood: {moodOf(g)}.
              </p>
            </Disclosure>

            {dossier.duplicate_cluster && (
              <Disclosure title="Similar reports nearby" note={`${Math.max(0, dossier.duplicate_cluster.tickets.length - 1)} more`}>
                <ul className="divide-y divide-slate-200">
                  {dossier.duplicate_cluster.tickets.map((t) => (
                    <li key={t.grievance_id}>
                      <button
                        type="button"
                        disabled={t.grievance_id === g.grievance_id}
                        onClick={() => onSelectTicketId(t.grievance_id)}
                        className="block w-full py-3 text-left hover:text-brand-600 disabled:text-slate-600"
                      >
                        <span className="font-semibold">
                          {t.grievance_id}
                          {t.grievance_id === g.grievance_id && " (this case)"}
                        </span>
                        <span className="block">{t.ai_summary}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </Disclosure>
            )}

            <Disclosure title="How past cases were solved" note={`${dossier.historical_precedents.length}`}>
              {stats && (
                <p className="mb-4">
                  Cases like this took {stats.avg_resolution_days} days on average, and{" "}
                  {Math.round(stats.breach_rate * 100)}% missed the deadline.
                </p>
              )}
              {dossier.historical_precedents.length === 0 ? (
                <p className="text-slate-600">No similar past case was found.</p>
              ) : (
                <ul className="divide-y divide-slate-200">
                  {dossier.historical_precedents.map((p) => (
                    <li key={p.grievance_id} className="py-3">
                      <p className="prose-line">{p.complaint_text}</p>
                      <p className="prose-line mt-1 text-slate-600">
                        {p.resolution_text || "No resolution recorded."}
                        {p.citizen_feedback ? ` Citizen: ${p.citizen_feedback.toLowerCase()}.` : ""}
                      </p>
                      {p.resolution_text && (
                        <button
                          type="button"
                          className="btn btn-quiet -ml-2 mt-1"
                          onClick={() => {
                            setAnswer(p.resolution_text || "");
                            document.getElementById("case-answer")?.focus();
                          }}
                        >
                          Use as a draft answer
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Disclosure>

            <Disclosure
              title="Contact the citizen"
              note={
                isProtected
                  ? "Kept private"
                  : dossier.contact.masked_phone
                    ? `${dossier.contact.masked_phone}, ${dossier.contact.checked ? "checked by SMS" : "not checked"}`
                    : "No phone"
              }
            >
              {isProtected ? (
                <p className="prose-line">
                  Calls and messages are turned off for this case. Someone at home could see a notification or answer a
                  shared phone. The citizen can read updates privately in the app.
                </p>
              ) : !vault.has_phone || !may("contact") ? (
                <p className="prose-line">
                  {!may("contact")
                    ? "Your login cannot contact citizens."
                    : dossier.contact.masked_phone
                      ? "The citizen typed this number but did not confirm it with a code, so nothing is sent to it. The updates are in the app."
                      : "The citizen gave no number. The updates are in the app."}
                </p>
              ) : (
                <div className="space-y-4">
                  <fieldset>
                    <legend className="label">Send by</legend>
                    <div className="flex flex-wrap gap-x-6 gap-y-2">
                      {CHANNELS.map(({ id, label }) => (
                        <label key={id} className="flex min-h-10 items-center gap-2">
                          <input
                            type="checkbox"
                            className="size-4 accent-brand-600"
                            checked={channels.includes(id)}
                            onChange={() =>
                              setChannels((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]))
                            }
                          />
                          {label}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <div>
                    <label htmlFor="citizen-note" className="label">
                      Message (optional)
                    </label>
                    <input
                      id="citizen-note"
                      className="field"
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="The repair team arrives tomorrow at 10 am"
                    />
                  </div>
                  <div className="flex flex-wrap gap-3">
                    <button type="button" className="btn" disabled={busy || !channels.length} onClick={() => void sendMessage()}>
                      Send update
                    </button>
                    <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => void previewCall()}>
                      Hear the call script
                    </button>
                  </div>
                  {script && (
                    <div className="rounded-lg bg-slate-100 p-4">
                      <p className="prose-line">{script.text}</p>
                      {script.audio && <audio controls autoPlay src={script.audio} className="mt-3 w-full" />}
                    </div>
                  )}
                </div>
              )}
            </Disclosure>

            <Disclosure title="History" note={`${dossier.audit_logs.length} ${dossier.audit_logs.length === 1 ? "entry" : "entries"}`}>
              <ol className="space-y-4">
                {dossier.audit_logs.map((entry) => (
                  <li key={entry.id}>
                    <p className="text-slate-600">
                      {when(entry.created_at)} · {entry.agent_or_user_name}
                    </p>
                    <p className="prose-line">{entry.decision_summary}</p>
                  </li>
                ))}
              </ol>
              <h3 className="mt-6 font-semibold">Sent to the department</h3>
              <ul className="mt-2 space-y-2">
                {dossier.work_orders.map((w) => (
                  <li key={w.work_order_id}>
                    {when(w.created_at)} · {delivery(w.dispatch_status)}
                  </li>
                ))}
              </ul>
              <h3 className="mt-6 font-semibold">Messages to the citizen</h3>
              {dossier.notifications.length === 0 ? (
                <p className="mt-2 text-slate-600">None yet.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {dossier.notifications.map((n) => (
                    <li key={n.id}>
                      {formatChannel(n.channel, n.message_body)} · {delivery(n.status)}
                      <span className="block text-slate-600">{n.message_body}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Disclosure>

            <Disclosure title="Rule and trace">
              <p className="prose-line">{explainPolicyInPlainEnglish(g, cat || undefined)}</p>
              {cat && (
                <p className="mt-3 text-slate-600">
                  {cat.category_id}, {cat.sla_days} day limit, AI confidence {Math.round(g.confidence_score * 100)}%, alias{" "}
                  {vault.anonymized_alias}
                </p>
              )}
              <p className="mt-3 text-slate-600">Trace {g.langfuse_trace_id || "not recorded"}</p>
            </Disclosure>
          </section>
        </div>

        <aside className="panel divide-y divide-slate-200 lg:sticky lg:top-6" aria-label="Decide">
          <div className="space-y-4 p-6">
            <h2 className="section-title">{step ? "Your decision" : "Status"}</h2>
            <p className="text-sm">
              {g.status === "Closed"
                ? "This case is closed."
                : isDone(g)
                  ? "Marked as fixed. The citizen has been asked to confirm."
                  : g.status === "In Progress"
                    ? `${dept?.department_name || "The department"} is working on it.${step ? "" : " The department marks it as fixed."}`
                    : whyHeld(g)}
            </p>
            {step && (
              <>
                <div>
                  <label htmlFor="case-answer" className="label">
                    Message to the citizen{step.needsAnswer ? "" : " (optional)"}
                  </label>
                  <textarea
                    id="case-answer"
                    rows={3}
                    className="field"
                    value={answer}
                    onChange={(e) => setAnswer(e.target.value)}
                    aria-describedby={formError ? "case-error" : undefined}
                  />
                </div>
                {step.needsAnswer && !g.identity_hiding && (
                  <label className="btn relative w-full focus-within:outline-2 focus-within:outline-brand-600">
                    {photoId ? "Photo added. Replace it" : "Add a photo of the repair"}
                    <input type="file" accept="image/*" className="absolute inset-0 opacity-0" onChange={(e) => void uploadPhoto(e)} />
                  </label>
                )}
              </>
            )}
            {formError && (
              <p id="case-error" role="alert" className="text-sm text-rose-700">
                {formError}
              </p>
            )}
            {step && (
              <button
                type="button"
                className="btn btn-primary w-full"
                disabled={busy}
                onClick={() =>
                  void changeStatus(
                    step.status,
                    step.status === "Resolved" ? "Marked as fixed. The citizen will confirm." : "Work started. The department has the order."
                  )
                }
              >
                {busy ? "Saving" : step.label}
              </button>
            )}
          </div>

          {may("field") && <FieldWork token={token} grievance={g} open={!isDone(g)} busy={busy} run={run} />}

          <WriteOutside
            key={g.grievance_id}
            token={token}
            grievance={g}
            dossier={dossier}
            mayOrder={may("order")}
            mayContact={may("contact")}
            notify={notify}
            onOpened={() => void load()}
          />

          {!may("move") && (
            <div className="p-6 text-sm">
              <h3 className="text-base font-semibold">Assigned to</h3>
              <p className="mt-1">{dept?.department_name || g.department_id}</p>
              <p className="text-slate-600">{g.assigned_officer}</p>
            </div>
          )}

          {may("move") && (
          <form
            className="space-y-3 p-6"
            onSubmit={(e) => {
              e.preventDefault();
              void assign(deptId, officer);
            }}
          >
            <h3 className="font-semibold">Assigned to</h3>
            <select
              id="case-department"
              aria-label="Department"
              className="field"
              value={deptId}
              onChange={(e) => {
                setDeptId(e.target.value);
                const team = teams.find((t) => t.department.department_id === e.target.value);
                if (team) setOfficer(team.primaryOfficer);
              }}
            >
              {departments.map((d) => (
                <option key={d.department_id} value={d.department_id}>
                  {d.department_name}
                </option>
              ))}
            </select>
            <select aria-label="Officer" className="field" value={officer} onChange={(e) => setOfficer(e.target.value)}>
              {officers.map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
            <button
              type="submit"
              className="btn w-full"
              disabled={deptId === g.department_id && officer === g.assigned_officer}
            >
              Save assignment
            </button>
          </form>
          )}

          {g.status !== "Closed" && may("sort") && (
            <Disclosure title="Wrong category?">
              <form
                className="space-y-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run(
                    () => api.correctCategory(token, g.grievance_id, { category_id: newCategory, reason: reason.trim() }),
                    "Category changed. Department and deadline were updated."
                  ).then((saved) => {
                    if (saved) {
                      setNewCategory("");
                      setReason("");
                    }
                  });
                }}
              >
                <select
                  aria-label="Correct category"
                  className="field"
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                >
                  <option value="">Choose the right category</option>
                  {categories
                    .filter((c) => c.category_id !== g.category_id)
                    .map((c) => (
                      <option key={c.category_id} value={c.category_id}>
                        {c.subcategory}
                      </option>
                    ))}
                </select>
                <input
                  aria-label="Reason"
                  className="field"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Why is it wrong?"
                />
                <button type="submit" className="btn w-full" disabled={busy || !newCategory || reason.trim().length < 3}>
                  Change category
                </button>
              </form>
            </Disclosure>
          )}

          {(otherStatuses.length > 0 || may("order")) && (
          <Disclosure title="Other actions">
            <div className="space-y-3">
              <select
                aria-label="Set another status"
                className="field"
                value={otherStatus}
                onChange={(e) => setOtherStatus(e.target.value)}
              >
                <option value="">Set another status</option>
                {otherStatuses.map((s) => (
                  <option key={s} value={s}>
                    {formatStatusBadge(s).label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn w-full"
                disabled={busy || !otherStatus}
                onClick={() => void changeStatus(otherStatus, "Status changed.")}
              >
                Save status
              </button>
              {may("order") && (
              <button
                type="button"
                className="btn w-full"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await api.createWorkOrder(token, {
                      grievance_id: g.grievance_id,
                      department_id: g.department_id,
                      notes: answer.trim() || "Sent again from the case page.",
                    });
                    return g;
                  }, "Work order sent again.")
                }
              >
                Send the work order again
              </button>
              )}
            </div>
          </Disclosure>
          )}
        </aside>
      </div>
    </div>
  );
}
