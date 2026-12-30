import type { CaseTab } from "../components/CaseExtensions";
import type { Grievance } from "./api";
import type { TaskPlan, Timeline } from "./extensions";
import { isAutoRouted, isDone, journeyStep, JOURNEY } from "./plainEnglish";

export interface FlowStep {
  label: string;
  state: "done" | "now" | "later";
  /** The tab that says more about it, and the part of that tab. */
  tab: CaseTab;
  part?: string;
}

/** The way of one case so far, and what still comes. Only the names of the steps, never a word of the complaint. */
export function flowOf(g: Grievance, timeline: Timeline | null, plan: TaskPlan | null): FlowStep[] {
  const closed = g.status === "Closed";
  const appealed = (g.dispute_count ?? 0) > 0;
  const at = appealed && !isDone(g) ? 2 : journeyStep(g.status);
  const begun = appealed || at > 0;
  const shared = plan?.state === "confirmed" ? plan.tasks.filter((task) => task.required) : [];
  const done = shared.filter((task) => task.status === "done").length;

  // Every level that got the case, once: by an appeal of the citizen, or because a deadline passed.
  const levels = new Map<string, FlowStep>();
  for (const item of timeline?.items ?? []) {
    if (item.kind !== "escalation" || !item.owner) continue;
    const who = item.owner.role === "district_head" ? "District head" : item.owner.title;
    const label = `${item.trigger === "dispute" ? "Appeal" : "Passed up"}: ${who}`;
    levels.set(label, { label, state: "done", tab: "work", part: "escalation" });
  }
  const passed = [...levels.values()];
  const pending = appealed && !isDone(g);
  if (pending && passed.length) passed[passed.length - 1] = { ...passed[passed.length - 1], state: "now" };

  const state = (step: number): FlowStep["state"] => (closed || at > step ? "done" : at === step ? "now" : "later");
  const start: FlowStep[] = [
    { label: JOURNEY[0], state: "done", tab: "complaint" },
    { label: isAutoRouted(g) ? "Sent by the rules" : begun ? "Checked by an officer" : "Waits for a check", state: begun ? "done" : "now", tab: "why" },
  ];
  const work: FlowStep = {
    label: shared.length ? `${JOURNEY[1]}, ${done} of ${shared.length} offices` : JOURNEY[1],
    state: pending ? "done" : begun ? state(1) : "later",
    tab: "work",
    part: shared.length ? "tasks" : undefined,
  };
  const fixed: FlowStep = { label: JOURNEY[2], state: appealed || at >= 2 ? "done" : "later", tab: "work" };
  const answer: FlowStep = { label: JOURNEY[3], state: closed ? "done" : isDone(g) ? "now" : "later", tab: "citizen" };
  return appealed ? [...start, work, fixed, ...passed, answer] : [...start, ...passed, work, fixed, answer];
}
