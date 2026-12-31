import { request, requestLines } from "./api";

/** The seven extensions of the organisers. Every address is in docs/extensions/API.md. */
export interface Fault {
  file: string;
  row: number | null;
  column: string | null;
  reason: string;
}
export interface PolicyOverview {
  active: string;
  since: string | null;
  types: number;
  departments: number;
  local_rules: number;
  questions: Array<{ field_id: string; question: string; type: string }>;
  supplied: string[];
  bad_masters: Record<string, string[]>;
}
export interface PolicyTry {
  at: string;
  by: string;
  version: string;
  result: "activated" | "repeated" | "refused";
  active: string;
  before?: string;
  faults?: Fault[];
}
export interface Activated {
  version: string;
  before: string;
  result: "activated" | "repeated";
  cases_checked?: number;
  cases_changed?: string[];
  cases_waiting?: number;
  /** The approved preview against what happened. Null: it was activated without one. */
  reconciled?: { planned: number; applied: number; pending: number; changed_since: number } | null;
}
export interface PreviewRow {
  grievance_id: string;
  category_id: string;
  filed_at: string;
  department: [string, string];
  due_at: [string, string];
  sla_days: [number, number];
  private: boolean;
  changes: string[];
  asks: Array<{ field_id: string; question: string }>;
  newly_overdue: boolean;
  kept_by_officer: boolean;
}
export interface PolicyPreview {
  active: string;
  version: string;
  same: boolean;
  /** The fingerprint of what was compared. It goes back with the approval, and an old one is refused. */
  plan: string;
  as_of: string;
  checked: number;
  affected: number;
  counts: Record<
    "moves" | "shorter" | "longer" | "newly_overdue" | "new_questions" | "review" | "protected" | "kept_by_officer" | "withdrawn",
    number
  >;
  rows: PreviewRow[];
  departments: Record<string, string>;
}
export interface CaseRules {
  version: string;
  sla_days: number;
  due_at: string;
  protected: boolean;
  human_review: boolean;
  evidence_mode: "before_after" | "officer_note" | null;
  missing: Record<string, { question: string; why: string }>;
  answers: Record<string, unknown>;
  steps: Array<{
    at: string;
    version: string;
    department: [string, string];
    due_at: [string, string];
    sla_days?: [number, number];
    review_added?: boolean;
    protected?: boolean;
  }>;
}
export interface BlockedOrder {
  at: string;
  grievance_id: string | null;
  source: string;
  source_title: string;
  found: Array<{ rule: string; asked: string; blocked: string }>;
}
interface Office {
  department_id: string;
  department: string;
}
export interface Task extends Office {
  task_id: string;
  title?: string;
  status: "waiting" | "ready" | "working" | "done" | "stopped";
  required: boolean;
  late: boolean;
  due_at: string;
}
export interface FullTask extends Task {
  title: string;
  waits_for: string[];
  started_at: string | null;
  done_at: string | null;
  progress: Array<Office & { at: string; photo: boolean; note: string }>;
  transfers: Array<{ at: string; from: Office; to: Office; reason: string }>;
  stopped: { at: string; responsible_title: string; reason: string } | null;
}
export interface PlannedTask {
  task_id: string;
  title: string;
  waits_for: string[];
}
export interface TaskPlan {
  protected: boolean;
  state: "none" | "proposed" | "confirmed";
  proposal: PlannedTask[] | null;
  tasks: FullTask[];
  waits_for: Task[];
  can_be_resolved: boolean | null;
  /** When all of it can be finished, and which tasks decide that. */
  outlook?: { expected_at: string; case_due_at: string; late_hours: number; path: string[]; holds_up: string; spare_hours: Record<string, number> } | null;
}
export interface OpenTask extends Task {
  grievance_id: string;
  protected: boolean;
}
export type PhotoDecision = "accept" | "reject" | "request_more";
export interface PhotoReview {
  pair: string | null;
  verdict: "plausible" | "needs_review" | "more_evidence";
  matched: string[];
  suspicious: string[];
  uncertain: string[];
  decision: { decision: PhotoDecision; reason: string; at?: string } | null;
}
export interface Silence {
  grievance_id: string;
  question: string;
  waiting_since: string;
  waiting_hours: number;
  urgent: boolean;
  protected: boolean;
  stopped: boolean;
  escalated_for_person: boolean;
  prompt: string;
  /** What happens by itself if the citizen goes on saying nothing. */
  next?: { what: "reminder" | "reminder_and_person" | "a_person_decides"; at: string | null };
  reminders: Array<{ number: number; sent_at: string; text: string }>;
}
export interface SilentCitizens {
  items: Silence[];
  summary: { urgent_unfinished_count: number };
}
interface Owner {
  role?: string;
  title: string;
  department: string | null;
}
export interface Escalated {
  grievance_id: string;
  owner: Owner;
  due_at: string;
  needs_person: boolean;
}
export interface TimelineItem {
  at: string;
  kind: "filed" | "decision" | "proof" | "escalation" | "warning" | "needs_person";
  trigger?: string;
  reason?: string;
  text?: string;
  from?: Owner;
  owner?: Owner;
  old_due_at?: string;
  due_at?: string;
}
export interface Timeline {
  age_hours: number;
  original_due_at: string;
  level: number;
  owner: Owner;
  due_at: string;
  needs_person: { at: string; reason: string } | null;
  items: TimelineItem[];
}
interface Cited {
  id: string;
  date: string;
  place: string;
  repaired: string | null;
}
export interface RecurringPlace {
  key: string;
  category_id: string;
  place: string;
  taluka: string;
  incident_count: number;
  report_count: number;
  incidents: Cited[][];
  /** Told while the damage was still open, so they start no new incident. */
  unclear: Cited[];
  related: Cited[];
  cause: string;
  against: string;
  strength: "low" | "medium" | "strong";
  proposal: string;
  repair_held_days: number[];
  trend: "shorter" | "longer" | "steady" | null;
  again_by: string | null;
  urgency: number;
  decision: { decision: "accept" | "refuse"; reason: string; at: string } | null;
  departments: string[];
  /** Only made-up past cases: nobody is sent out. */
  live: boolean;
  inspection: Inspection | null;
}
export type InspectionState = "assigned" | "started" | "submitted" | "returned" | "verified";
export interface Inspection {
  number: string;
  state: InspectionState;
  name: string;
  due_at: string;
  history: Array<{ at: string; state: InspectionState; by: string; note: string }>;
}
/** What the field worker sees of it. */
export interface MyInspection {
  number: string;
  state: InspectionState;
  service: string;
  place: string;
  taluka: string;
  due: string;
  late: boolean;
  times: number;
  instruction: string;
  returned: string;
}
export interface RepairSet {
  windows: Array<{ days: number; came_back: number; repairs: number; too_early: number }>;
  repairs: Array<{
    category_id: string; place: string; taluka: string; repaired: string; came_back: string | null; reports: Cited[]; next_reports: Cited[];
  }>;
}
export interface Lasting {
  as_of: string;
  private_left_out: number;
  confirmed: RepairSet;
  unconfirmed: RepairSet;
  practice: RepairSet;
}

/** One step of a demonstration, with what the server really answered. */
export interface ShowStep {
  title: string;
  ok: boolean;
  says: string;
  rows?: Array<[string, string]>;
  table?: { head: string[]; rows: string[][] };
  photos?: Array<{ src: string; label: string }>;
  credit?: string;
  /** How long the server worked on it. */
  ms: number;
}
export type ShowLine = { extension: number; step?: ShowStep; end?: boolean };

const at = (path: string) => `/api/extensions${path}`;
const get = <T,>(token: string, path: string) => request<T>(at(path), token);
const post = <T,>(token: string, path: string, body?: unknown) =>
  request<T>(at(path), token, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) });
const id = encodeURIComponent;

export const extensions = {
  /** What each extension will check. The server also loads the program now, so that the first click need not wait. */
  getReady: (token: string) => request<{ plan: Record<number, string[]> }>("/api/admin/extension-show", token),
  /** Plays one extension, or with 0 all seven, on an empty server. The real cases are not touched. */
  show: (token: string, extension: number, words: string, signal: AbortSignal, onLine: (line: ShowLine) => void) =>
    requestLines<ShowLine>("/api/admin/extension-show", token, { method: "POST", body: JSON.stringify({ extension, words }), signal }, onLine),

  rules: (token: string) => get<PolicyOverview>(token, "/policy"),
  rulesLog: (token: string) => get<PolicyTry[]>(token, "/policy/log"),
  useRules: (token: string, version: string, bad_master?: string, plan?: string) =>
    post<Activated>(token, "/policy/activate", { version, bad_master, plan }),
  previewRules: (token: string, rules: string | FormData, offset = 0) =>
    rules instanceof FormData
      ? post<PolicyPreview>(token, `/policy/preview/upload?offset=${offset}`, rules)
      : post<PolicyPreview>(token, `/policy/preview?offset=${offset}`, { version: rules }),
  uploadRules: (token: string, form: FormData) => post<Activated>(token, "/policy/upload", form),
  caseRules: (token: string, gid: string, reveal = false) =>
    get<CaseRules>(token, `/policy/cases/${id(gid)}${reveal ? "?reveal=true" : ""}`),

  blocked: (token: string, gid?: string) =>
    get<BlockedOrder[]>(token, `/security/log${gid ? `?grievance_id=${id(gid)}` : ""}`),

  templates: (token: string) => get<Record<string, PlannedTask[]>>(token, "/tasks/templates"),
  openTasks: (token: string) => get<OpenTask[]>(token, "/tasks"),
  tasks: (token: string, gid: string) => get<TaskPlan>(token, `/tasks/${id(gid)}`),
  confirmTasks: (token: string, gid: string, plan: { accept_proposal: true } | { template: string } | { tasks: Array<{ task_id: string; title: string; department_id: string; days: number }> }) =>
    post<TaskPlan>(token, `/tasks/${id(gid)}`, plan),
  moveTask: (
    token: string,
    gid: string,
    taskId: string,
    step: "start" | "progress" | "done" | "transfer" | "decide",
    body: { note?: string; attachment_id?: string; department_id?: string; reason?: string } = {}
  ) => post<FullTask>(token, `/tasks/${id(gid)}/${id(taskId)}/${step}`, body),

  photoReview: (token: string, gid: string) => get<PhotoReview>(token, `/evidence/${id(gid)}`),
  decidePhoto: (token: string, gid: string, pair: string, decision: PhotoDecision, reason: string) =>
    post<PhotoReview>(token, `/evidence/${id(gid)}/decision`, { pair, decision, reason }),

  silent: (token: string) => get<SilentCitizens>(token, "/silence"),
  silence: (token: string, gid: string) => get<{ waiting: false } | ({ waiting: true } & Silence)>(token, `/silence/${id(gid)}`),

  escalated: (token: string) => get<Escalated[]>(token, "/escalation"),
  timeline: (token: string, gid: string) => get<Timeline>(token, `/escalation/${id(gid)}/timeline`),

  recurring: (token: string) => get<{ findings: RecurringPlace[] }>(token, "/hotspots/"),
  decidePlace: (token: string, key: string, decision: "accept" | "refuse", reason: string, work: { officer_id?: string; days?: number } = {}) =>
    post(token, `/hotspots/${key}/decision`, { decision, reason, ...work }),
  checkInspection: (token: string, number: string, result: "verified" | "returned", note: string) =>
    post(token, `/hotspots/inspections/${id(number)}/check`, { result, note }),
  lasting: (token: string) => get<Lasting>(token, "/hotspots/lasting"),
  myInspections: (token: string, language: string) => get<MyInspection[]>(token, `/hotspots/my-inspections?language=${language}`),
  moveInspection: (token: string, number: string, language: string, note?: string) =>
    post<MyInspection>(token, `/hotspots/my-inspections/${id(number)}/${note ? "done" : "start"}?language=${language}`, note ? { note } : {}),
};

export const taskWord: Record<Task["status"], string> = {
  waiting: "Waits for another task",
  ready: "Can start",
  working: "Being done",
  done: "Done",
  stopped: "Needs a decision",
};
export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : "That did not work. Please try again.";
/** The rows of an uploaded file that are wrong. The server sends them beside the message. */
export const faultsOf = (error: unknown): Fault[] => (error as { faults?: Fault[] } | null)?.faults ?? [];
