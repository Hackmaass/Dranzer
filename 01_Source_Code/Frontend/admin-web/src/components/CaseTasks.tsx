import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Department, type Officer } from "../lib/api";
import { extensions, messageOf, taskWord, type FullTask, type PlannedTask, type TaskPlan } from "../lib/extensions";
import { formatDay, formatTime } from "../lib/plainEnglish";

type Step = "progress" | "done" | "transfer" | "decide";
const STEPS: Record<Step, { button: string; ask: string; save: string }> = {
  progress: { button: "Add a note", ask: "What happened so far?", save: "Save the note" },
  done: { button: "It is done", ask: "What was done?", save: "Mark as done" },
  transfer: { button: "Not our task", ask: "Why does it belong to another office?", save: "Send it there" },
  decide: { button: "Decide", ask: "Why?", save: "Save the decision" },
};
const TEMPLATE: Record<string, string> = {
  burst_pipe: "Burst pipe: pipe, road and streetlight",
  road: "Broken road: pipe check, then the road",
  streetlight: "Streetlight, then the footpath around it",
};
const PAINT: Record<FullTask["status"], string> = {
  waiting: "bg-slate-100 text-slate-700",
  ready: "bg-amber-400 text-slate-900",
  working: "bg-slate-800 text-white",
  done: "bg-emerald-600 text-white",
  stopped: "bg-rose-600 text-white",
};

/** One case, several offices: each has its own task, and a task can wait for another one. */
export function CaseTasks({
  token,
  grievanceId,
  officer,
  departments,
  hideIdentity,
  appealed = false,
  version,
  notify,
  onChanged,
}: {
  token: string;
  grievanceId: string;
  officer: Officer;
  departments: Department[];
  hideIdentity: boolean;
  /** The citizen said "No", so a finished task can go back to its office. */
  appealed?: boolean;
  /** Changes when the case was loaded again, so the work of another office shows here too. */
  version?: unknown;
  notify: (text: string) => void;
  onChanged?: () => void;
}) {
  const [plan, setPlan] = useState<TaskPlan | null>(null);
  const [templates, setTemplates] = useState<Record<string, PlannedTask[]>>({});
  const [template, setTemplate] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<{ task: string; step: Step } | null>(null);
  const may = (word: Officer["may"][number]) => officer.may.includes(word);

  const load = useCallback(async () => {
    try {
      setPlan(await extensions.tasks(token, grievanceId));
      setError("");
    } catch (err) {
      setError(messageOf(err));
    }
  }, [token, grievanceId]);
  useEffect(() => {
    void load();
  }, [load, version]);
  useEffect(() => {
    extensions.templates(token).then(setTemplates, () => {}); // Without them the proposal still works.
  }, [token]);

  const save = async (work: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setError("");
    try {
      await work();
      setOpen(null);
      notify(done);
      await load();
      onChanged?.();
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  };

  if (!plan) {
    return error ? (
      <p role="alert">
        {error}{" "}
        <button type="button" className="btn ml-2" onClick={() => void load()}>Try again</button>
      </p>
    ) : (
      <div className="skeleton h-16" role="status" aria-label="Loading the tasks" />
    );
  }

  const titles = new Map([...plan.tasks, ...plan.waits_for].map((task) => [task.task_id, task.title ?? "a task of another office"]));
  const mayPlan = may("move") && plan.can_be_resolved !== null && (!plan.protected || may("supervise"));

  /** The finished task stays in the story. Its office gets the same work once more, and the case waits for it. */
  const again = (task: FullTask) => {
    const base = task.task_id.replace(/-again-\d+$/, "").slice(0, 20);
    const n = plan.tasks.filter((other) => other.task_id.startsWith(`${base}-again-`)).length + 1;
    return save(
      () => extensions.confirmTasks(token, grievanceId, { tasks: [{ task_id: `${base}-again-${n}`, title: task.title, department_id: task.department_id, days: 1 }] }),
      `Sent back to ${task.department}.`
    );
  };
  const goesBack = (task: FullTask) =>
    appealed && mayPlan && may("supervise") && task.status === "done" && !plan.tasks.some((other) => other.title === task.title && other.status !== "done");

  const submit = (task: FullTask, step: Step) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const words = String(form.get("words")).trim();
    const office = String(form.get("office") ?? "");
    const photo = form.get("photo");
    void save(async () => {
      const file = photo instanceof File && photo.size ? await api.uploadMedia(token, photo, hideIdentity) : null;
      const body =
        step === "progress" || step === "done"
          ? { note: words, attachment_id: file?.attachment_id }
          : { reason: words, department_id: office || undefined };
      await extensions.moveTask(token, grievanceId, task.task_id, step, body);
    }, step === "done" ? "Task done." : step === "transfer" ? "The task was sent to the other office." : "Saved.");
  };

  return (
    <div className="space-y-4">
      {plan.state === "none" && <p className="text-slate-600">One office can do this alone. Share it out if others have to help.</p>}
      {plan.proposal && (
        <div>
          <p>This needs more than one office. Suggested by fixed rules, and nothing starts before you agree:</p>
          <ol className="mt-2 list-decimal space-y-1 pl-5">
            {plan.proposal.map((task) => (
              <li key={task.task_id}>
                {task.title}
                {task.waits_for.length > 0 && <span className="text-slate-600"> (after: {task.waits_for.map((name) => plan.proposal!.find((t) => t.task_id === name)?.title ?? name).join(", ")})</span>}
              </li>
            ))}
          </ol>
          {mayPlan && (
            <button type="button" className="btn mt-3" disabled={busy} onClick={() => void save(() => extensions.confirmTasks(token, grievanceId, { accept_proposal: true }), "The tasks were given to the offices.")}>
              Give out these tasks
            </button>
          )}
        </div>
      )}

      {plan.outlook && plan.tasks.length > 1 && (
        <p className={`rounded-lg p-4 ${plan.outlook.late_hours > 0 ? "bg-amber-50 text-amber-900" : "bg-slate-50"}`}>
          At this pace everything is done on {formatTime(plan.outlook.expected_at)}
          {plan.outlook.late_hours > 0 ? `, ${plan.outlook.late_hours >= 48 ? `${Math.round(plan.outlook.late_hours / 24)} days` : `${plan.outlook.late_hours} hours`} after the deadline of the complaint.` : ", in time."}{" "}
          <strong className="font-semibold">{titles.get(plan.outlook.holds_up) ?? "One task"}</strong> decides that.
        </p>
      )}

      <ol className="divide-y divide-slate-200 empty:hidden">
        {plan.tasks.map((task) => {
          const own = !officer.department_id && !officer.taluka ? true : officer.department_id === task.department_id;
          const active = task.status === "ready" || task.status === "working";
          const steps: Step[] = !own
            ? []
            : task.status === "stopped"
              ? may("accounts") ? ["decide"] : []
              : [
                  ...(task.status === "working" && may("start") ? (["progress"] as const) : []),
                  ...(task.status === "working" && may("resolve") ? (["done"] as const) : []),
                  ...(task.status !== "done" && may("move") && (!plan.protected || may("supervise")) ? (["transfer"] as const) : []),
                ];
          const step = open?.task === task.task_id ? open.step : null;
          return (
            <li key={task.task_id} className="py-4 first:pt-0" aria-label={task.title}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <h3 className="font-semibold">{task.title}</h3>
                <span className="flex gap-2">
                  {task.late && <span className="tag bg-rose-600 text-white">Late</span>}
                  <span className={`tag ${PAINT[task.status]}`}>{taskWord[task.status]}</span>
                </span>
              </div>
              <p className="text-slate-600">
                {task.department}
                {task.done_at ? `, done ${formatDay(task.done_at)}` : `, due ${formatDay(task.due_at)}`}
                {!task.required && ", not required"}
              </p>
              {task.status === "waiting" && <p>Starts after: {task.waits_for.map((name) => titles.get(name) ?? name).join(", ")}</p>}
              {task.stopped && <p className="mt-1">Waits for the {task.stopped.responsible_title}: {task.stopped.reason}</p>}
              {(task.progress.length > 0 || task.transfers.length > 0) && (
                <ul className="mt-2 space-y-1 text-slate-600">
                  {task.transfers.map((move) => (
                    <li key={move.at}>{formatTime(move.at)}: from {move.from.department} to {move.to.department}. {move.reason}</li>
                  ))}
                  {task.progress.map((entry) => (
                    <li key={entry.at}>{formatTime(entry.at)}: {entry.note || "Photo added"}{entry.photo && entry.note ? " (with photo)" : ""}</li>
                  ))}
                </ul>
              )}
              {goesBack(task) && (
                <button type="button" className="btn mt-3" disabled={busy} onClick={() => void again(task)}>
                  Send back to this office
                </button>
              )}
              {(steps.length > 0 || (own && task.status === "ready")) && !step && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {own && task.status === "ready" && may("start") && (
                    <button type="button" className="btn" disabled={busy} onClick={() => void save(() => extensions.moveTask(token, grievanceId, task.task_id, "start"), "Work on this task started.")}>
                      Start
                    </button>
                  )}
                  {steps.map((name) => (
                    <button key={name} type="button" className={name === "transfer" ? "btn btn-quiet" : "btn"} disabled={busy} onClick={() => setOpen({ task: task.task_id, step: name })}>
                      {STEPS[name].button}
                    </button>
                  ))}
                </div>
              )}
              {step && (active || task.status === "stopped" || step === "transfer") && (
                <form className="mt-3 space-y-3" onSubmit={submit(task, step)}>
                  {(step === "transfer" || step === "decide") && (
                    <label className="block">
                      <span className="label">Office</span>
                      <select name="office" className="field" required={step === "transfer"} defaultValue="">
                        <option value="">{step === "decide" ? "Nobody, the task is not needed" : "Choose an office"}</option>
                        {departments
                          .filter((d) => step === "decide" || d.department_id !== task.department_id)
                          .map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
                      </select>
                    </label>
                  )}
                  <label className="block">
                    <span className="label">{STEPS[step].ask}</span>
                    <textarea name="words" className="field" rows={2} required minLength={3} maxLength={500} autoFocus />
                  </label>
                  {(step === "progress" || step === "done") && !hideIdentity && (
                    <label className="block">
                      <span className="label">Photo of the repair (if you have one)</span>
                      <input name="photo" type="file" accept="image/*" className="field" />
                    </label>
                  )}
                  <div className="flex gap-2">
                    <button type="submit" className="btn" disabled={busy}>{busy ? "Saving" : STEPS[step].save}</button>
                    <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => setOpen(null)}>Cancel</button>
                  </div>
                </form>
              )}
            </li>
          );
        })}
      </ol>

      {plan.waits_for.length > 0 && (
        <p className="text-slate-600">
          Other offices are before you: {plan.waits_for.map((task) => `${task.title ?? "a task"} (${task.department}, ${taskWord[task.status].toLowerCase()})`).join("; ")}
        </p>
      )}
      {plan.state === "confirmed" && plan.can_be_resolved === false && (
        <p className="font-semibold">The case can be marked as fixed when no task is open.</p>
      )}
      {mayPlan && plan.state === "none" && Object.keys(templates).length > 0 && (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void save(() => extensions.confirmTasks(token, grievanceId, { template }), "The tasks were given to the offices.");
          }}
        >
          <label className="min-w-0 flex-1">
            <span className="label">Share the work between offices</span>
            <select className="field" value={template} onChange={(event) => setTemplate(event.target.value)}>
              <option value="">Choose the kind of damage</option>
              {Object.keys(templates).map((name) => <option key={name} value={name}>{TEMPLATE[name] ?? name}</option>)}
            </select>
          </label>
          <button type="submit" className="btn" disabled={busy || !template}>Give out these tasks</button>
        </form>
      )}
      {error && <p role="alert" className="text-rose-700">{error}</p>}
    </div>
  );
}
