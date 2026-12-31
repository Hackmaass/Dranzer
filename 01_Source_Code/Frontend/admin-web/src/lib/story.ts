import { useCallback, useEffect, useRef, useState } from "react";
import { api, subscribeAdminEvents, type Grievance, type Officer, type RoleChoice } from "./api";
import { extensions, type TaskPlan } from "./extensions";
import { isDone } from "./plainEnglish";

/** The offices of the guided demo, in the order in which one complaint goes through them. */
export interface Office {
  name: string;
  choice: RoleChoice;
}
const desk = (name: string, department_id: string): Office => ({ name, choice: { role: "department_officer", department_id } });
export const SORTING: Office = { name: "Grievance officer", choice: { role: "grievance_officer" } };
/** The same desk, once the citizen has said "No". */
export const SUPERVISOR: Office = { ...SORTING, name: "Supervisor" };
export const HEAD: Office = { name: "District head", choice: { role: "district_head" } };
const DESKS = [desk("Water Supply", "D002"), desk("Public Works", "D001"), desk("Electricity", "D005")];
export const OFFICES = [SORTING, ...DESKS, HEAD];

const same = (a: Office, role: string, department: string | null | undefined) =>
  a.choice.role === role && (a.choice.department_id ?? null) === (department ?? null);
export const officeOf = (officer: Officer, found: Case | null): Office =>
  (officer.role === "grievance_officer" && (found?.grievance.dispute_count ?? 0) > 0 ? SUPERVISOR : undefined) ??
  OFFICES.find((office) => same(office, officer.role, officer.department_id)) ?? { name: officer.department_name ?? officer.role_title, choice: { role: officer.role } };

export interface Case {
  grievance: Grievance;
  plan: TaskPlan;
}
export interface Step {
  /** Null: the citizen, on the phone. */
  office: Office | null;
  what: string;
  state: "done" | "now" | "later" | "skipped";
}

const deskOf = (id: string, name: string): Office => DESKS.find((d) => d.choice.department_id === id) ?? desk(name.replace(/ Department$/, ""), id);

/** What has happened, whose turn it is, and what can still come. */
export function stepsOf(found: Case | null): Step[] {
  const g = found?.grievance;
  const plan = found?.plan;
  const no = g?.dispute_count ?? 0;
  const closed = g?.status === "Closed";
  const fixed = !!g && isDone(g);
  const shared = plan?.state === "confirmed";
  const owner = g ? deskOf(g.department_id, g.department_id) : DESKS[0];
  const begun = !!g && !["Submitted", "In Review"].includes(g.status);

  const rows: Array<[Office | null, string, boolean]> = [
    [null, "Sends the complaint from the phone", !!g],
    [SORTING, "Checks it, shares out the work and starts it", begun && (shared || plan?.state === "none")],
    ...(shared
      ? plan!.tasks.filter((task) => task.required).map((task): [Office, string, boolean] => [deskOf(task.department_id, task.department), task.title, task.status === "done"])
      : !plan || plan.state === "proposed"
        ? [
            [DESKS[0], "Repair the pipe", false],
            [DESKS[1], "Repair the road", false],
            [DESKS[2], "Check and repair the streetlight", false],
          ] satisfies Array<[Office, string, boolean]>
        : []),
    [owner, "Tells the citizen that it is fixed", fixed || no > 0],
    [null, "Is it fixed? “No” goes to the supervisor", closed || no > 0],
    [SUPERVISOR, "Looks at it again and has it repaired", no > 1 || (no === 1 && fixed)],
    [null, "Is it fixed now? “No” goes to the district head", (closed && no > 0) || no > 1],
    [HEAD, "Takes it over and has it repaired", no > 1 && fixed],
    [null, "“Yes” closes the complaint", closed],
  ];
  // From here on nothing happened, because the citizen said "Yes" earlier.
  let now = false;
  return rows.map(([office, what, done]) => {
    if (done) return { office, what, state: "done" };
    if (closed) return { office, what, state: "skipped" };
    const state = now ? "later" : "now";
    now = true;
    return { office, what, state };
  });
}

/** Where this office finds the case. A helping office may not open it, but its own task is under "Delays". */
export function pathFor(office: Office, found: Case | null): string {
  if (!found) return "overview";
  const { grievance_id, department_id } = found.grievance;
  const helps = office.choice.department_id && office.choice.department_id !== department_id;
  return `${helps ? "sla" : "case"}/${encodeURIComponent(grievance_id)}`;
}

const KEPT = "takrarsathi_guided_story";
interface Kept {
  token: string | null;
  /** The complaints that were there before. */
  before: string[] | null;
  id: string | null;
}
const readKept = (): Kept => {
  try {
    return { token: null, before: null, id: null, ...(JSON.parse(sessionStorage.getItem(KEPT) ?? "{}") as Partial<Kept>) };
  } catch {
    return { token: null, before: null, id: null };
  }
};

/** Follows the first complaint that arrives after this tab was opened, whichever office is on the screen. */
export function useStory() {
  const [found, setFound] = useState<Case | null>(null);
  const [away, setAway] = useState(false);
  const kept = useRef<Kept>(readKept());
  const keep = (change: Partial<Kept>) => {
    kept.current = { ...kept.current, ...change };
    sessionStorage.setItem(KEPT, JSON.stringify(kept.current));
  };

  const load = useCallback(async () => {
    try {
      kept.current.token ?? keep({ token: (await api.openRole(HEAD.choice)).access_token });
      const token = kept.current.token!;
      const queue = await api.getQueue(token).catch(async (err) => {
        keep({ token: null }); // The session is over, or the server began anew. The next try signs in again.
        throw err;
      });
      if (!kept.current.before) keep({ before: queue.map((g) => g.grievance_id) });
      if (kept.current.id && !queue.some((g) => g.grievance_id === kept.current.id)) keep({ id: null, before: [] });
      const { before, id } = kept.current;
      const arrived = queue.filter((g) => !before!.includes(g.grievance_id)).sort((a, b) => a.created_at.localeCompare(b.created_at))[0];
      const now = id ?? arrived?.grievance_id ?? null;
      if (now !== id) keep({ id: now });
      const grievance = queue.find((g) => g.grievance_id === now);
      setFound(grievance ? { grievance, plan: await extensions.tasks(token, grievance.grievance_id) } : null);
      setAway(false);
    } catch {
      setAway(true);
    }
  }, []);

  useEffect(() => {
    void load();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const soon = () => {
      clearTimeout(timer);
      timer = setTimeout(() => void load(), 250);
    };
    const stop = subscribeAdminEvents(() => kept.current.token, { onEvent: soon, onStatusChange: (status) => status !== "connecting" && soon() });
    return () => {
      clearTimeout(timer);
      stop();
    };
  }, [load]);

  useEffect(() => {
    if (!away) return;
    const timer = setInterval(() => void load(), 4000);
    return () => clearInterval(timer);
  }, [away, load]);

  /** Forget this complaint and wait for the next one. */
  const again = useCallback(() => {
    keep({ before: null, id: null });
    void load();
  }, [load]);

  return { found, away, again };
}
