import { ChevronDown, ChevronUp, TriangleAlert } from "lucide-react";
import { Segments } from "../components/Segments";
import { useCallback, useEffect, useMemo, useRef, useState, ViewTransition, type ChangeEvent, type ReactNode } from "react";
import { AuthenticatedMediaImage } from "../components/AuthenticatedMediaImage";
import { AgentTalk, ContactCitizen, FieldWork, InShort, WriteOutside } from "../components/CaseParts";
import { CaseExtensions, type CaseTab } from "../components/CaseExtensions";
import { Disclosure, Journey, PageSkeleton, Part, priorityLabel, Stone } from "../components/ui";
import { api, type Category, type Department, type FullTicketDossier, type Grievance, type May, type Officer } from "../lib/api";
import { AI_LABEL, buildTeamDirectory, explainPolicyInPlainEnglish, formatAnswers, formatChannel, formatDelivery, formatLanguagePlain, formatStatusBadge, formatTimeLeft, isDone, lateAlert, maybeNoComplaint, moodOf, whyHeld, formatTime } from "../lib/plainEnglish";
import { flowOf } from "../lib/workflow";

interface CaseDetailPageProps {
  grievanceId: string;
  token: string;
  officer: Officer;
  categories: Category[];
  departments: Department[];
  /** The case as the complaints list last saw it. */
  listed?: Grievance;
  /** The cases before and after this one in the list. */
  previousId?: string;
  nextId?: string;
  /** The most urgent other case that waits for this officer. */
  waiting?: Grievance;
  notify: (text: string, undo?: () => void) => void;
  onBack: () => void;
  onTicketUpdated: (updated: Grievance) => void;
  onSelectTicketId: (id: string) => void;
}

const DELIVERY: Record<string, string> = {
  SIMULATED_SENT: "Simulated, nothing left this server",
  HELD_FOR_OFFICER: "Held until an officer starts the work",
  PENDING: "Sending",
  DELIVERED: "Delivered to the department",
  FAILED: "Could not be delivered",
  COMPLETED: "Department reported it done",
  REPLACED: "Replaced by a newer order",
  LIVE_SENT: "Sent",
  WITHHELD_SAFETY_LOCK: "Not sent, to protect the citizen",
  SKIPPED_ANONYMOUS: "Not sent, anonymous complaint",
  SKIPPED_NO_EMAIL: "Not sent, no email address",
};
const delivery = (status: string) => DELIVERY[status] ?? formatDelivery(status);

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

/** The same stone as in the list: it grows out of the row that was opened. */
const BigStone = ({ ticket }: { ticket: Grievance }) => (
  <ViewTransition name={`stone-${ticket.grievance_id}`} default="none" share="stone-grows">
    <Stone ticket={ticket} big />
  </ViewTransition>
);

export function CaseDetailPage({
  grievanceId,
  token,
  officer: me,
  categories,
  departments,
  listed,
  previousId,
  nextId,
  waiting,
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
  const [writing, setWriting] = useState(false);
  const [otherStatus, setOtherStatus] = useState("");
  const [photoId, setPhotoId] = useState<string | null>(null);
  const [exception, setException] = useState("");
  const [deptId, setDeptId] = useState("");
  const [officer, setOfficer] = useState("");
  const [newCategory, setNewCategory] = useState("");
  const [reason, setReason] = useState("");
  const [tab, setTab] = useState<CaseTab>("complaint");
  /** This officer has just changed the state of the case. */
  const [saved, setSaved] = useState(false);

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
  const listedAt = listed?.updated_at;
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

  const teams = useMemo(() => buildTeamDirectory(departments, categories, []), [departments, categories]);
  const officers = useMemo(() => {
    const list = teams.find((t) => t.department.department_id === deptId)?.suggestedOfficers ?? [];
    return officer && !list.includes(officer) ? [officer, ...list] : list;
  }, [teams, deptId, officer]);

  if (loadError) {
    return (
      <div className="space-y-4 p-4 lg:p-8">
        <header className="room">
          <h1 className="page-title">Case not available</h1>
        </header>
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
  if (!dossier) {
    // The list already knows what this is, so its stone and name are here at once.
    if (!listed) return <div className="p-4 lg:p-8"><PageSkeleton /></div>;
    return (
      <div className="case-read">
        <header className="case-head">
          <div className="flex items-center gap-4 sm:gap-5">
            <BigStone ticket={listed} />
            <h1 className="page-title">{categories.find((c) => c.category_id === listed.category_id)?.subcategory || listed.category_id}</h1>
          </div>
        </header>
        <div className="p-6">
          <PageSkeleton inside />
        </div>
      </div>
    );
  }

  const { grievance: g, category: cat, department: dept, vault_summary: vault, category_historical_stats: stats } = dossier;
  const badge = formatStatusBadge(g.status);
  const time = formatTimeLeft(g);
  const may = (word: May) => me.may.includes(word);
  const next = nextStep(g.status);
  const step = next && may(NEEDS[next.status]) ? next : null;
  const showAnswer = !!step && (step.needsAnswer || writing || !!answer);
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
  const run = async (change: () => Promise<Grievance>, done: string | ((updated: Grievance) => string)) => {
    setBusy(true);
    setFormError(null);
    try {
      const updated = await change();
      onTicketUpdated({ ...updated, anonymized_alias: g.anonymized_alias });
      if (movedAway(updated)) return true;
      notify(typeof done === "string" ? done : done(updated));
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
    const stored = await run(
      () =>
        api.updateStatus(token, g.grievance_id, {
          status,
          resolution_text: answer.trim() || undefined,
          after_attachment_id: photoId || undefined,
          proof_exception: (status === "Resolved" && exception.trim()) || undefined,
        }),
      // A doubtful photo holds the case back, and the citizen is told nothing yet.
      (updated) => (status === "Resolved" && updated.status !== "Resolved" ? "Not marked as fixed yet: the photo is in doubt and has to be checked." : done)
    );
    if (stored) {
      setSaved(true);
      setAnswer("");
      setWriting(false);
      setPhotoId(null);
      setException("");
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

  const addBeforePhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    void run(
      async () => api.addBeforePhoto(token, g.grievance_id, (await api.uploadMedia(token, file, g.identity_hiding)).attachment_id),
      "The photo from before the repair was added."
    );
  };

  const field = g.field;
  /** What the officer has to know before pressing the button. */
  const situation =
    g.status === "Closed"
      ? "This case is closed."
      : isDone(g)
        ? "Marked as fixed. The citizen has been asked to confirm."
        : field?.state === "done"
          ? `${field.name} says that the work is done. Check the note and the photo${step ? ", then tell the citizen" : ""}.`
          : g.status === "In Progress"
            ? `${dept?.department_name || "The department"} is working on it.${step ? "" : " The department marks it as fixed."}`
            : whyHeld(g);
  const mayAsk = may("contact") && !isProtected && !isDone(g) && !!g.vault_id;
  const waitingName = waiting && (categories.find((c) => c.category_id === waiting.category_id)?.subcategory || waiting.category_id);

  const name = cat?.subcategory || g.category_id;
  const brief = g.case_notes?.brief;
  const goNext = waiting && (
    <button type="button" className="btn btn-act min-h-12 w-full !justify-start text-left" onClick={() => onSelectTicketId(waiting.grievance_id)}>
      Next for you: {waitingName}, {waiting.broad_location_locality}
    </button>
  );

  return (
    <CaseExtensions token={token} grievance={g} officer={me} departments={departments} notify={notify} onChanged={load}>
      {(more) => (
        <article className="case">
          <div className="case-read">
            <header className="case-head">
              <button type="button" className="btn btn-quiet -ml-2 justify-self-start xl:hidden" onClick={onBack}>
                Back to complaints
              </button>
              <div className="flex items-center gap-4 sm:gap-5">
                <BigStone ticket={g} />
                <div className="min-w-0 flex-1">
                  <h1 className="page-title">{name}</h1>
                  <p className="mt-0.5 text-base font-medium">{g.broad_location_locality}, {g.broad_location_taluka}</p>
                  <p className="flex flex-wrap gap-x-4 text-sm text-slate-600">
                    <span className="whitespace-nowrap">{g.grievance_id}</span>
                    <span>Filed {formatTime(g.created_at)}</span>
                  </p>
                  {/* Only what is out of the ordinary. The state itself stands in the four steps below. */}
                  <div className="mt-1.5 flex flex-wrap gap-2 empty:hidden">
                    {critical && <span className="tag gap-1 bg-rose-600 text-white"><TriangleAlert className="size-3.5" aria-hidden="true" />{priorityLabel(g.priority)}</span>}
                    {["Disputed", "Escalated"].includes(g.status) && <span className={`tag ${badge.className}`}>{badge.label}</span>}
                    {late && time.state === "ok" && <span className={`tag ${late.className}`}>{late.label}</span>}
                    {isProtected && <span className="tag bg-slate-800 text-white">Identity and exact place hidden</span>}
                  </div>
                </div>
              </div>
              <Journey
                status={g.status}
                steps={flowOf(g, more.timeline, more.tasks)}
                onStep={(step) => {
                  setTab(step.tab);
                  // The tab has to be there before its part can come into view.
                  setTimeout(() => document.getElementById(step.part ?? `part-${step.tab}`)?.scrollIntoView({ block: "start", behavior: "smooth" }), 60);
                }}
              />
              <Segments role="tablist" aria-label="Parts of this complaint">
                {TABS.map(({ id, label }) => {
                  const needs = more.needs.some((need) => need.tab === id);
                  return (
                    <button
                      key={id}
                      id={`tab-${id}`}
                      type="button"
                      role="tab"
                      className="choice"
                      aria-selected={tab === id}
                      aria-controls={`part-${id}`}
                      tabIndex={tab === id ? 0 : -1}
                      onClick={() => setTab(id)}
                      onKeyDown={(event) => {
                        const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
                        if (!step) return;
                        const to = TABS[(TABS.findIndex((t) => t.id === id) + step + TABS.length) % TABS.length].id;
                        setTab(to);
                        document.getElementById(`tab-${to}`)?.focus();
                      }}
                    >
                      {label}
                      {needs && <i className="dot" role="img" aria-label="needs you" />}
                    </button>
                  );
                })}
              </Segments>
            </header>

            <Tab id="complaint" now={tab}>
              {maybeNoComplaint(g) && (
                <p className="case-part text-sm">
                  <span className="block rounded-lg bg-amber-50 p-4 text-amber-900">
                    <strong className="font-semibold">Not a complaint? </strong>
                    The AI thinks that this may be a joke or a test. It never closes such a message by itself. Please read it and decide.
                  </span>
                </p>
              )}
              <section className="case-part" aria-label="What the citizen said">
            <blockquote lang={g.original_language} className="said">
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
                        {kind === "before" ? "Before the repair" : "After the repair"}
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
              {brief && (
                <div className="case-part">
                  <InShort
                    brief={brief}
                    mapLink={dossier.map_link}
                    asked={g.case_notes?.asked ?? []}
                    onAsk={mayAsk && !g.case_notes?.question ? () => setTab("citizen") : undefined}
                  />
                </div>
              )}
              {dossier.duplicate_cluster && (
                <Part title="Similar reports nearby" note={`${Math.max(0, dossier.duplicate_cluster.tickets.length - 1)} more`}>
                {formatAnswers(dossier.duplicate_cluster) && (
                  <p className="font-semibold">{formatAnswers(dossier.duplicate_cluster)}</p>
                )}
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
                        <span className={`tag ml-2 ${formatStatusBadge(t.status).className}`}>{formatStatusBadge(t.status).label}</span>
                        <span className="block">{t.ai_summary}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                </Part>
              )}
            </Tab>

            <Tab id="work" now={tab}>
              {more.work}
              <Part title="Sent to the department" note={dossier.work_orders.length ? undefined : "Nothing yet"}>
              <ul className="mt-2 space-y-2">
                {dossier.work_orders.map((w) => (
                  <li key={w.work_order_id}>
                    {formatTime(w.created_at)},{" "}
                    {w.webhook_payload?.sent_by === "email" && w.dispatch_status === "DELIVERED"
                      ? "Emailed to the department"
                      : delivery(w.dispatch_status)}
                    {w.webhook_payload?.ask && <span className="prose-line block text-slate-600">{w.webhook_payload.ask}</span>}
                    {w.webhook_payload?.ask && w.dispatch_status === "HELD_FOR_OFFICER" && may("order") && ["In Progress", "Escalated"].includes(g.status) && (
                      <button
                        type="button"
                        className="btn mt-2"
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            await api.releaseWorkOrder(token, w.work_order_id);
                            return (await api.getFullDossier(token, g.grievance_id)).grievance;
                          }, "The proposed order was sent. It replaces the open one.")
                        }
                      >
                        Send this order instead
                      </button>
                    )}
                  </li>
                ))}
              </ul>
              </Part>
              {(may("order") || (may("contact") && dossier.contact.whatsapp)) && (
                <Part title="Write in Gmail or WhatsApp">
                  <div className="max-w-md">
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
                  </div>
                </Part>
              )}
              <Part title="How past cases were solved" note={`${dossier.historical_precedents.length}`}>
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
                            setTimeout(() => document.getElementById("case-answer")?.focus());
                          }}
                        >
                          Use as a draft answer
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              </Part>
            </Tab>

            <Tab id="citizen" now={tab}>
              {more.citizen}
              <Part
                id="contact"
                title="Contact the citizen"
                note={
                  isProtected
                    ? "Kept private"
                    : dossier.contact.masked_phone
                      ? `${dossier.contact.masked_phone}, ${dossier.contact.checked ? "checked by SMS" : "not checked"}`
                      : "No phone"
                }
              >
              <ContactCitizen
                key={g.grievance_id}
                token={token}
                dossier={dossier}
                mayContact={may("contact")}
                notify={notify}
                onDone={load}
              />
              </Part>
              <Part title="Messages to the citizen">
              {dossier.notifications.length === 0 ? (
                <p className="mt-2 text-slate-600">None yet.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {dossier.notifications.map((n) => (
                    <li key={n.id}>
                      {formatChannel(n.channel, n.message_body)}, {delivery(n.status)}
                      <span className="block text-slate-600">{n.message_body}</span>
                    </li>
                  ))}
                </ul>
              )}
              </Part>
            </Tab>

            <Tab id="why" now={tab}>
              <Part title={`Why ${priorityLabel(g.priority).toLowerCase()}, and why this deadline`}>
              {dossier.priority_explained && (
                <ul className="mb-3 list-disc space-y-1 pl-5">
                  {dossier.priority_explained.safety_rule && <li>A safety rule keeps this case at high priority or above.</li>}
                  {dossier.priority_explained.factors.map((f) => (
                    <li key={f.name}>
                      {f.name === "vulnerable_people" ? `Vulnerable people: ${f.reason.charAt(0).toLowerCase()}${f.reason.slice(1)}` : f.reason}
                    </li>
                  ))}
                </ul>
              )}
              <p className="prose-line">{explainPolicyInPlainEnglish(g, cat || undefined)}</p>
              {cat && (
                <p className="mt-3 text-slate-600">
                  {cat.category_id}, {cat.sla_days} day limit, alias {vault.anonymized_alias}
                </p>
              )}
              </Part>
              {more.why}
              <Part title="How the AI agents worked" note={`${agentSteps.length} steps`}>
              <div className="mb-5 rounded-lg bg-brand-50 p-4">
                <p className="text-xs text-slate-600">{AI_LABEL}</p>
                <p className="prose-line mt-1 whitespace-pre-wrap">{g.ai_explanation}</p>
                <p className="mt-2 text-slate-600">
                  {Math.round(g.confidence_score * 100)}% sure of the type. Mood: {moodOf(g)}.
                </p>
              </div>
              <AgentTalk entries={agentSteps} />
              {g.langfuse_trace_url && (
                <a
                  href={g.langfuse_trace_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-4 inline-block font-semibold underline underline-offset-4"
                >
                  Open the public trace in Langfuse
                </a>
              )}
              <p className="mt-3 text-slate-600">Trace {g.langfuse_trace_id || "not recorded"}</p>
              </Part>
              <Part title="History" note={`${dossier.audit_logs.length} ${dossier.audit_logs.length === 1 ? "entry" : "entries"}`}>
              <ol className="space-y-4">
                {dossier.audit_logs.map((entry) => (
                  <li key={entry.id}>
                    <p className="text-slate-600">
                      {formatTime(entry.created_at)}, {entry.agent_or_user_name}
                    </p>
                    <p className="prose-line">{entry.decision_summary}</p>
                  </li>
                ))}
              </ol>
              </Part>
            </Tab>
          </div>

          <div className="case-side">
            <section className="act on-plate" aria-label="Your decision">
              <div className="mb-3 flex items-center justify-between max-xl:hidden">
                <span className="text-sm text-[#d8d5c6]">{step ? "Your decision" : "Nothing to decide"}</span>
                <span className="flex gap-1">
                  <button type="button" className="step" title="Key K" aria-label="Previous" disabled={!previousId} onClick={() => previousId && onSelectTicketId(previousId)}>
                    <ChevronUp className="size-5" aria-hidden="true" />
                  </button>
                  <button type="button" className="step" title="Key J" aria-label="Next" disabled={!nextId} onClick={() => nextId && onSelectTicketId(nextId)}>
                    <ChevronDown className="size-5" aria-hidden="true" />
                  </button>
                </span>
              </div>
              <p className="act-says">{situation}</p>
              {step && !isDone(g) && brief?.first_step && (
                <p className="mt-2 text-sm text-[#d8d5c6] max-xl:hidden">
                  <strong className="font-semibold text-amber-400">First step: </strong>
                  {brief.first_step}
                  <span className="mt-1 block text-xs">{brief.by === "fixed rules" ? "Written by fixed rules" : AI_LABEL}</span>
                </p>
              )}
              {more.needs.map(({ tab: where, what }) => (
                <button key={what} type="button" className="mt-2 block min-h-8 text-left text-sm font-semibold text-amber-400 underline underline-offset-4" onClick={() => setTab(where)}>
                  {what}
                </button>
              ))}
              {formError && (
                <p id="case-error" role="alert" className="mt-3 rounded-lg bg-white px-3 py-2 text-sm font-semibold text-rose-700">
                  {formError}
                </p>
              )}
              {/* The work of this officer went out. The next complaint is one press away; this one can still go on. */}
              {step && saved && goNext && <div className="mt-4">{goNext}</div>}
              {step ? (
                <div className="act-do" data-saved={saved || undefined}>
            {showAnswer && (
              <div>
                <label htmlFor="case-answer" className="label">
                  Message to the citizen{step.needsAnswer ? "" : " (optional)"}
                </label>
                <textarea
                  id="case-answer"
                  rows={1}
                  className="field grows"
                  autoFocus={writing}
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  aria-describedby={formError ? "case-error" : undefined}
                />
              </div>
            )}
            {more.photosAsked && (!g.image_url || (step.needsAnswer && !photoId && !g.after_image_url)) && (
              <div className="space-y-2 text-sm">
                <p>
                  The rules ask for a photo before and after this repair.
                  {!g.image_url && " There is none from before it."}
                </p>
                {!g.image_url && !g.identity_hiding && (
                  <label className="btn relative min-h-11 focus-within:outline-2 focus-within:outline-brand-600">
                    Add a photo from before
                    <input type="file" accept="image/*" aria-label="Photo from before the repair" className="absolute inset-0 opacity-0" disabled={busy} onChange={addBeforePhoto} />
                  </label>
                )}
                {step.needsAnswer && may("supervise") && (
                  <div>
                    <label htmlFor="case-exception" className="label">Or accept it without the photos, because</label>
                    <input id="case-exception" className="field" minLength={5} maxLength={500} value={exception} onChange={(e) => setException(e.target.value)} />
                  </div>
                )}
              </div>
            )}
                  <div className="act-buttons">
              {!showAnswer && (
                <button type="button" className="btn min-h-11 whitespace-nowrap" onClick={() => setWriting(true)}>
                  Add a message
                </button>
              )}
              {step.needsAnswer && !g.identity_hiding && (
                <label className="btn relative min-h-11 whitespace-nowrap focus-within:outline-2 focus-within:outline-brand-600">
                  {photoId ? "Photo added" : "Add a photo"}
                  <input type="file" accept="image/*" aria-label="Photo of the repair" className="absolute inset-0 opacity-0" onChange={(e) => void uploadPhoto(e)} />
                </label>
              )}
              <button
                type="button"
                className="btn btn-act min-h-12 whitespace-nowrap"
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
                  </div>
                </div>
              ) : (
                <div className="mt-4">{goNext ?? <p className="text-sm">Nothing else is waiting for you.</p>}</div>
              )}
            </section>

            <aside className="case-who" aria-label="Who does the work">
              <div className="px-5 pb-4 pt-5 text-sm">
                <h2 className="section-title">Who does the work</h2>
                <p className="mt-1.5 font-semibold">{dept?.department_name || g.department_id}</p>
                <p className="text-slate-600">{g.assigned_officer}</p>
              </div>
              {may("field") && <FieldWork token={token} grievance={g} open={!isDone(g)} busy={busy} run={run} />}
          {may("move") && (
          <Disclosure title="Give it to another office">
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void assign(deptId, officer);
            }}
          >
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
          </Disclosure>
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
        </article>
      )}
    </CaseExtensions>
  );
}

const TABS: Array<{ id: CaseTab; label: string }> = [
  { id: "complaint", label: "Complaint" },
  { id: "work", label: "Work" },
  { id: "citizen", label: "Citizen" },
  { id: "why", label: "Why and history" },
];

/** All four stay in the page, so that nothing half-written is lost when the officer looks at another one. */
function Tab({ id, now, children }: { id: CaseTab; now: CaseTab; children: ReactNode }) {
  return (
    <div id={`part-${id}`} role="tabpanel" aria-labelledby={`tab-${id}`} hidden={id !== now}>
      {children}
    </div>
  );
}
