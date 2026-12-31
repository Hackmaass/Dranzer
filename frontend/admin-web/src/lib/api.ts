import { GUIDED, GUIDED_API, plainWords } from "./guided";

const BUILD_API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.toString().trim() || "";
export const API_BASE_URL =
  typeof window !== "undefined" &&
  window.location.hostname !== "localhost" &&
  window.location.hostname !== "127.0.0.1" &&
  (!BUILD_API_BASE_URL || BUILD_API_BASE_URL.includes("localhost"))
    ? window.location.origin
    : BUILD_API_BASE_URL || "http://localhost:8000";

export interface Category {
  category_id: string;
  category: string;
  subcategory: string;
  responsible_department_id: string;
  responsible_department: string;
  default_assignee: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  default_priority: string;
  auto_resolution_allowed: boolean;
  policy_note: string;
}

export interface Department {
  department_id: string;
  department_name: string;
  service_scope: string;
  jurisdiction_type: string;
  jurisdiction_mapping: string;
  contact_email_demo: string;
  contact_channel: string;
  mock_webhook_id: string;
  is_real_contact: boolean;
  notes?: string | null;
}

export interface HistoricalGrievance {
  grievance_id: string;
  complaint_text: string;
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  broad_location_taluka: string;
  broad_location_locality: string;
  submission_date: string;
  resolution_date: string | null;
  status: string;
  resolution_text: string | null;
  citizen_feedback: string | null;
  priority: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  resolution_actor: string;
  ai_auto_closed: boolean;
}

export interface RetrievedCaseRef {
  grievance_id: string;
  category_id?: string;
  taluka?: string;
  status?: string;
  resolution_actor?: string;
  similarity?: number;
}

export type Role = "district_head" | "grievance_officer" | "tahsildar" | "department_officer" | "field_worker";

/** What a role may do. The server checks every one of them again. */
export type May =
  | "start"
  | "order"
  | "contact"
  | "field"
  | "sort"
  | "move"
  | "resolve"
  | "groups"
  | "supervise"
  | "accounts";

export interface Officer {
  officer_id: string;
  username: string;
  full_name: string;
  role: Role;
  role_title: string;
  department_id: string | null;
  department_name: string | null;
  taluka: string | null;
  may: May[];
  must_change_password: boolean;
}

/** One line of the page "Logins". */
export interface OfficerLogin extends Officer {
  active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface RoleOffer {
  roles: Array<{ role: Role; title: string; needs: "department_id" | "taluka" | null }>;
  departments: Array<{ department_id: string; department_name: string }>;
  talukas: string[];
}

/** Whose page the head of the district can open. */
export interface Offices extends RoleOffer {
  field_workers: Array<{ officer_id: string; full_name: string; department_id: string }>;
}

export interface RoleChoice {
  role: Role;
  department_id?: string;
  taluka?: string;
}

/** The password is in this answer and nowhere else. */
export interface NewLogin {
  officer: OfficerLogin;
  password: string;
}

export interface FieldWorker {
  officer_id: string;
  full_name: string;
  open_cases: number;
}

/** What a field worker sees of a case. The words are in the language of the page. */
export interface FieldCase {
  grievance_id: string;
  state: "given" | "started" | "done";
  service: string;
  place: string;
  taluka: string;
  due: string;
  late: boolean;
  urgent: boolean;
  private: boolean;
  words: string;
  photo: boolean;
  after_photo: boolean;
  instruction: string;
  note: string;
}

/** The case in short answers. "by" is the AI model, or "fixed rules". */
export interface CaseBrief {
  what: string;
  where: string;
  since: string;
  affected: string;
  danger: string;
  missing: string[];
  first_step: string;
  by: string;
}

/** A detail that an officer can ask the citizen for. */
export type Detail = "place" | "since";

export interface FieldState {
  officer_id: string;
  name: string;
  state: "given" | "started" | "done";
  instruction?: string | null;
  note?: string | null;
  given_at?: string | null;
  started_at?: string | null;
  done_at?: string | null;
}

export interface Grievance {
  grievance_id: string;
  vault_id: string | null;
  duplicate_group_id: string | null;
  anonymized_alias: string | null;
  original_language: string;
  raw_complaint_text: string;
  english_complaint_text: string;
  image_url: string | null;
  before_media_version: string | null;
  ai_image_assessment: string | null;
  after_image_url: string | null;
  after_media_version: string | null;
  ai_verification_assessment: string | null;
  category_id: string;
  department_id: string;
  assigned_officer: string;
  broad_location_taluka: string;
  broad_location_locality: string;
  geo_lat: number | null;
  geo_lng: number | null;
  location_precision: string;
  priority: string;
  status: string;
  sensitive: boolean;
  identity_hiding: boolean;
  auto_resolution_allowed: boolean;
  ai_summary: string;
  ai_explanation: string;
  sentiment: string | null;
  confidence_score: number;
  policy_gate_reason: string;
  retrieved_case_ids: RetrievedCaseRef[];
  sla_days: number;
  due_at: string;
  sla_risk_score: number;
  sla_alert_status: string;
  langfuse_trace_id: string | null;
  langfuse_trace_url: string | null;
  resolution_actor: string;
  resolution_text: string | null;
  ai_auto_closed: boolean;
  dispute_reason: string | null;
  dispute_count: number;
  created_at: string;
  updated_at: string;
  case_notes?: {
    brief?: CaseBrief;
    /** The question that the chat asked, and the answer. */
    asked?: Array<{ question: string; answer: string }>;
    suggestion?: "NOT_A_COMPLAINT";
    /** What an officer asked and the citizen has not answered yet. */
    question?: Detail;
  };
  /** The field worker who has the case, and how far the work is. */
  field?: FieldState | null;
  /** Other reports that are probably about the same problem. */
  linked_reports?: number;
}

export interface FullPrecedentCase extends HistoricalGrievance {
  similarity?: number | null;
}

export interface District {
  name: { en: string; mr: string; hi: string };
  map_center: [number, number];
  talukas: { name: string; local_name: string; lat: number; lng: number }[];
}

export interface SupervisorAlert {
  alert_id: string;
  grievance_id: string;
  level: "ESCALATED" | "BREACHED";
  created_at: string;
  acknowledged_at: string | null;
}

export interface PriorityExplained {
  level: string;
  safety_rule: boolean;
  factors: {
    name: "severity" | "urgency" | "people_affected" | "vulnerable_people";
    points: number;
    verified: boolean;
    reason: string;
  }[];
}

export interface FullTicketDossier {
  grievance: Grievance;
  priority_explained?: PriorityExplained | null;
  category: Category | null;
  department: Department | null;
  vault_summary: {
    anonymized_alias: string;
    has_phone: boolean;
    has_email: boolean;
    masked_phone: string | null;
    masked_email: string | null;
    identity_protected: boolean;
  };
  /** The citizen's number, only masked. "checked": proved with a code by SMS. */
  contact: { masked_phone: string | null; checked: boolean; whatsapp: boolean };
  /** Never for a private case or a hidden name. */
  map_link: string | null;
  work_order_email: string;
  historical_precedents: FullPrecedentCase[];
  duplicate_cluster: DuplicateGroup | null;
  work_orders: WorkOrder[];
  notifications: NotificationOutboxItem[];
  audit_logs: AuditLogEntry[];
  category_historical_stats: {
    total_cases: number;
    resolved_cases: number;
    breached_cases: number;
    breach_rate: number;
    satisfied_cases?: number;
    not_satisfied_cases?: number;
    satisfaction_rate?: number;
    avg_resolution_days: number;
  } | null;
}

export interface OutreachStatusResponse {
  notification_mode: string;
  whatsapp_configured: boolean;
  twilio_configured: boolean;
  elevenlabs_configured: boolean;
  recent_notifications: NotificationOutboxItem[];
}

export interface VoicePreviewResponse {
  grievance_id: string;
  protected_mode: boolean;
  department_name: string;
  call_script: string;
  whatsapp_preview: string;
  masked_phone: string | null;
  masked_email: string | null;
}

export interface CommandAssistantResponse {
  answer: string;
  referenced_grievance_ids: string[];
  suggested_tab: string | null;
  mode: "gemini" | "deterministic";
}

export interface DepartmentAnalytics {
  department_id: string;
  department_name: string;
  service_scope: string;
  live_total: number;
  live_open: number;
  live_urgent: number;
  live_sla_risk: number;
  historical_total: number;
  historical_open: number;
  historical_resolved: number;
  historical_breached: number;
  historical_satisfied: number;
  historical_not_satisfied: number;
  combined_queries: number;
  breach_rate: number;
  satisfaction_rate: number;
  avg_resolution_days: number;
  attention_score: number;
  attention_level: "High Focus" | "Watch" | "Steady";
  focus_reason: string;
}

export interface TalukaAnalytics {
  taluka: string;
  live_total: number;
  live_open: number;
  live_sensitive: number;
  live_sla_risk: number;
  historical_total: number;
  historical_open: number;
  historical_breached: number;
  combined_queries: number;
  top_issue: string;
  top_localities: Array<{ locality: string; count: number }>;
  attention_score: number;
  attention_level: "High Focus" | "Watch" | "Steady";
  focus_reason: string;
}

export interface CategoryAnalytics {
  category_id: string;
  category: string;
  subcategory: string;
  department_id: string;
  department_name: string;
  sla_days: number;
  sensitive: boolean;
  live_total: number;
  live_open: number;
  historical_total: number;
  historical_open: number;
  historical_resolved: number;
  historical_breached: number;
  historical_satisfied: number;
  historical_not_satisfied: number;
  combined_queries: number;
  breach_rate: number;
  satisfaction_rate: number;
  avg_resolution_days: number;
}

export interface AutoClosedBrief {
  live_count: number;
  live_cases: Array<{
    grievance_id: string;
    category_id: string;
    subcategory: string;
    department_name: string;
    taluka: string;
    locality: string;
    status: string;
    confidence_score: number;
    sla_days: number;
    policy_gate_reason: string;
    ai_summary: string;
    resolution_text: string;
    reasons: string[];
  }>;
  historical_count: number;
  historical_top_categories: Array<{
    category_id: string;
    subcategory: string;
    count: number;
  }>;
  historical_samples: Array<{
    grievance_id: string;
    category_id: string;
    subcategory: string;
    taluka: string;
    resolution_text: string;
    citizen_feedback: string;
  }>;
  guardrails_summary: string;
}

export interface CommandAnalytics {
  summary: {
    live_total: number;
    live_open: number;
    live_needs_review: number;
    live_sensitive: number;
    live_disputed: number;
    live_at_risk: number;
    historical_total: number;
    historical_open: number;
    historical_resolved: number;
    historical_breached: number;
    historical_satisfied: number;
    historical_not_satisfied: number;
    departments_count: number;
    categories_count: number;
    talukas_count: number;
  };
  focus_highlights: {
    top_department_id: string | null;
    top_department_name: string;
    top_department_reason: string;
    top_taluka_name: string;
    top_taluka_reason: string;
    top_category_name: string;
    top_category_reason: string;
  };
  departments: DepartmentAnalytics[];
  talukas: TalukaAnalytics[];
  categories: CategoryAnalytics[];
  auto_closed_brief: AutoClosedBrief;
}

export interface DuplicateGroup {
  group_id: string;
  title: string;
  category_id: string;
  broad_location_taluka: string;
  broad_location_locality: string | null;
  status: "SUGGESTED" | "CONFIRMED" | "DISMISSED";
  created_at: string;
  tickets: Array<{
    grievance_id: string;
    status: string;
    broad_location_locality: string;
    ai_summary: string;
    created_at: string;
  }>;
}

export interface HotspotTaluka {
  taluka: string;
  lat: number;
  lng: number;
  historical_count: number;
  live_count: number;
  sensitive_count: number;
  escalated_count: number;
  civic_pins: Array<{
    grievance_id: string;
    category_id: string;
    locality: string;
    status: string;
    lat: number;
    lng: number;
  }>;
}

export interface AuditLogEntry {
  id: number;
  grievance_id: string;
  actor: string;
  agent_or_user_name: string;
  model_name: string | null;
  confidence_score: number | null;
  action: string;
  policy_rule_applied: string;
  decision_summary: string;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}

export interface WorkOrder {
  work_order_id: string;
  grievance_id: string;
  department_id: string;
  mock_webhook_id: string;
  dispatch_status: string;
  /** `ask`: what is special about this order. A held one with it was proposed by the Case Officer agent. */
  webhook_payload?: { sent_by?: "webhook" | "email" | "simulation"; ask?: string };
  created_by: string;
  created_at: string;
}

export interface NotificationOutboxItem {
  id: string;
  grievance_id: string;
  channel: string;
  recipient_masked: string;
  message_body: string;
  status: string;
  created_at: string;
}

export interface AdminLiveEvent {
  id: string;
  type: string;
  timestamp: string;
  data: Record<string, unknown>;
}

export type LiveStreamStatus = "connecting" | "live" | "reconnecting";

export interface SlaSweepResponse {
  checked_count: number;
  escalated_count: number;
  breached_count: number;
  at_risk_count: number;
  escalated_ids: string[];
  swept_at: string;
}

export interface AuthSessionBridge {
  onUnauthorized: (originSessionId: number) => void;
  resolveSessionId: (requestToken: string | null) => number;
}

let authBridge: AuthSessionBridge | null = null;

export function registerUnauthorizedHandler(bridge: AuthSessionBridge | null): () => void {
  authBridge = bridge;
  return () => {
    if (authBridge === bridge) {
      authBridge = null;
    }
  };
}

async function fetchWithAuthRetry(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<Response> {
  const requiresSessionTracking = Boolean(token);
  let originBridge: AuthSessionBridge | null = null;
  let originSessionId = -1;
  if (requiresSessionTracking) {
    originBridge = authBridge;
    if (!originBridge) {
      throw new Error("Officer session handler is not initialized yet.");
    }
    originSessionId = originBridge.resolveSessionId(token);
  }
  const headers: Record<string, string> = {
    ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${API_BASE_URL}${GUIDED ? GUIDED_API : ""}${path}`, { ...init, headers }).catch((err: unknown) => {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error("Could not reach the server. Check your connection and try again.");
  });
  if (res.status === 401 && requiresSessionTracking && originBridge && authBridge === originBridge) {
    originBridge.onUnauthorized(originSessionId);
  }
  return res;
}

async function parseErrorMessage(res: Response): Promise<string> {
  const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  if (typeof body?.detail === "string" && body.detail.trim()) return body.detail;
  // Never show raw JSON or a proxy's HTML page to an officer.
  if (res.status === 422) return "Something in the form is not valid. Check it and try again.";
  if (res.status >= 500) return "The server had a problem. Please try again.";
  return `That did not work (error ${res.status}). Please try again.`;
}

export type TamperHow = "words" | "words_and_code" | "remove";
export interface Proof {
  lines: number;
  intact: boolean;
  broken_entry_id: number | null;
  seal: { code: string; entry_id: number; entry_number: number; created_at: string } | null;
  newest_lines: Array<Pick<AuditLogEntry, "id" | "grievance_id" | "agent_or_user_name" | "decision_summary" | "created_at" | "entry_hash">>;
  rules_version: string;
}
export interface Tampered {
  found: boolean;
  seal_still_there: boolean;
  entry_id?: number;
  why?: "CHANGED" | "DOES_NOT_FOLLOW";
  after_it?: number;
  code_in_the_log?: string;
  code_of_these_words?: string;
}
export interface ReplayedCase {
  grievance_id: string;
  problem: string;
  sure: number;
  before: string;
  after: string;
}
export interface Replay {
  cases: number;
  same: number;
  different: ReplayedCase[];
  changed: ReplayedCase[];
  protected: number;
  protected_released: number;
  sure_from_today: number;
  rules_version: string;
}

export type DrillOutcome =
  | "confirmed" | "confirmed_after_proof" | "caught_by_agent" | "caught_by_citizen" | "held_back" | "stopped" | "closed_unrepaired";
export interface DrillCase {
  number: number;
  grievance_id: string | null;
  problem: string;
  place: string;
  step: "waiting" | "filing" | "checking" | "asking" | "ended";
  reports: Array<{ words: string; photo: "new" | "old" | null; answer: string | null }>;
  citizen: "fixed" | "not_fixed" | null;
  outcome: DrillOutcome | null;
  /** Only told when the case has ended. */
  repaired: boolean | null;
}
export interface Drill {
  allowed: boolean;
  why_not: string | null;
  can_use_ai: boolean;
  with_ai: boolean;
  running: boolean;
  score: Record<
    "claimed" | "confirmed" | "after_proof" | "caught" | "caught_by_agent" | "caught_by_citizen" | "held_back" | "stopped"
    | "closed_unrepaired" | "on_their_word", number
  >;
  cases: DrillCase[];
}

export async function request<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const res = await fetchWithAuthRetry(path, token, init);
  if (!res.ok) {
    const { faults } = ((await res.clone().json().catch(() => null)) ?? {}) as { faults?: unknown }; // Of a refused file.
    throw Object.assign(new Error(await parseErrorMessage(res)), Array.isArray(faults) ? { faults } : {});
  }
  return (res.status === 204 ? undefined : GUIDED ? JSON.parse(plainWords(await res.text())) : await res.json()) as T;
}

/** For an answer that grows: each line of JSON is handed on as soon as it is here. */
export async function requestLines<T>(path: string, token: string, init: RequestInit, onLine: (line: T) => void): Promise<void> {
  const res = await fetchWithAuthRetry(path, token, init);
  if (!res.ok || !res.body) throw new Error(await parseErrorMessage(res));
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    const lines = (rest + (value ?? "")).split("\n");
    rest = done ? "" : lines.pop()!;
    for (const line of lines) if (line.trim()) onLine(JSON.parse(line) as T);
    if (done) return;
  }
}

export const api = {
  // ---------------------------------------------------------------- the officer's own login
  signIn: (username: string, password: string) =>
    request<{ access_token: string; expires_at: string; officer: Officer }>("/api/auth/officer/login", null, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  /** Only a server on a developer's computer offers this. Every other one answers 404. */
  offeredRoles: () => request<RoleOffer>("/api/auth/officer/demo", null),
  openRole: (choice: RoleChoice) =>
    request<{ access_token: string; expires_at: string; officer: Officer }>("/api/auth/officer/demo", null, {
      method: "POST",
      body: JSON.stringify(choice),
    }),
  /** Does this server have the guided demo? Without it the sign-in page says nothing about it. */
  hasGuided: () => fetch(`${API_BASE_URL}${GUIDED_API}/api/auth/officer/demo`).then((res) => res.ok, () => false),
  offices: (token: string) => request<Offices>("/api/auth/officer/offices", token),
  whoAmI: (token: string) => request<Officer>("/api/auth/officer/me", token),
  signOut: (token: string) => fetchWithAuthRetry("/api/auth/officer/logout", token, { method: "POST" }),
  choosePassword: (token: string, current_password: string, new_password: string) =>
    request<{ changed: boolean }>("/api/auth/officer/password", token, {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),

  // ---------------------------------------------------------------- logins, only for the head of the district
  getLogins: (token: string) => request<OfficerLogin[]>("/api/admin/officers", token),
  makeLogin: (
    token: string,
    person: { full_name: string; username: string; role: Role; department_id: string | null; taluka: string | null }
  ) => request<NewLogin>("/api/admin/officers", token, { method: "POST", body: JSON.stringify(person) }),
  makeStarterTeam: (token: string) =>
    request<NewLogin[]>("/api/admin/officers/starter-team", token, { method: "POST" }),
  changeLogin: (
    token: string,
    officerId: string,
    changes: Partial<Pick<OfficerLogin, "full_name" | "role" | "department_id" | "taluka" | "active">>
  ) =>
    request<OfficerLogin>(`/api/admin/officers/${officerId}`, token, {
      method: "PATCH",
      body: JSON.stringify(changes),
    }),
  giveNewPassword: (token: string, officerId: string) =>
    request<{ password: string }>(`/api/admin/officers/${officerId}/password`, token, { method: "POST" }),

  // ---------------------------------------------------------------- work in the field
  getFieldWorkers: (token: string, departmentId: string) =>
    request<FieldWorker[]>(`/api/admin/field-workers?department_id=${encodeURIComponent(departmentId)}`, token),
  /** Without an officer the work is taken back. */
  giveToFieldWorker: (token: string, id: string, officer_id: string | null, instruction = "") =>
    request<Grievance>(`/api/grievances/${id}/field-worker`, token, {
      method: "PATCH",
      body: JSON.stringify({ officer_id, instruction }),
    }),
  getMyWork: (token: string, language: string) =>
    request<FieldCase[]>(`/api/field/cases?language=${language}`, token),
  startMyWork: (token: string, id: string, language: string) =>
    request<FieldCase>(`/api/field/cases/${id}/start?language=${language}`, token, { method: "POST" }),
  addMyBeforePhoto: (token: string, id: string, language: string, attachment_id: string) =>
    request<FieldCase>(`/api/field/cases/${id}/before-photo?language=${language}`, token, { method: "POST", body: JSON.stringify({ attachment_id }) }),
  finishMyWork: (
    token: string,
    id: string,
    language: string,
    report: { note: string; after_attachment_id?: string }
  ) =>
    request<FieldCase>(`/api/field/cases/${id}/done?language=${language}`, token, {
      method: "POST",
      body: JSON.stringify(report),
    }),

  // ---------------------------------------------------------------- other programs, with everything filled in
  openInGmail: (token: string, id: string, email: { kind: "work_order" | "reminder" | "question"; to?: string }) =>
    request<{ url: string }>(`/api/admin/grievances/${id}/gmail`, token, {
      method: "POST",
      body: JSON.stringify(email),
    }),
  openInWhatsApp: (token: string, id: string) =>
    request<{ url: string }>(`/api/admin/grievances/${id}/whatsapp`, token, { method: "POST" }),

  /** The question appears in the citizen's chat. */
  askCitizen: (token: string, id: string, about: Detail) =>
    request<void>(`/api/admin/grievances/${id}/ask`, token, { method: "POST", body: JSON.stringify({ about }) }),

  /** A computer voice calls the citizen. In test mode nobody is called. */
  callCitizen: (token: string, id: string) =>
    request<{ status: string; words: string }>(`/api/admin/grievances/${id}/call`, token, { method: "POST" }),

  getDistrict: () => request<District>("/api/district", null),
  getCategories: (token: string) => request<Category[]>("/api/categories", token),
  getDepartments: (token: string) => request<Department[]>("/api/departments", token),
  getHistory: (token: string, params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request<HistoricalGrievance[]>(`/api/grievances/history${qs ? `?${qs}` : ""}`, token);
  },

  /** Every case, most urgent first. The server sends at most 500 at a time. */
  getQueue: async (token: string, params: Record<string, string> = {}) => {
    const all = new Map<string, Grievance>();
    for (let offset = 0; ; offset += 500) {
      const qs = new URLSearchParams({ ...params, limit: "500", offset: String(offset) }).toString();
      const page = await request<Grievance[]>(`/api/admin/queue?${qs}`, token);
      page.forEach((g) => all.set(g.grievance_id, g));
      if (page.length < 500) return [...all.values()];
    }
  },

  assignGrievance: (
    token: string,
    id: string,
    payload: { department_id?: string; assigned_officer: string; reason: string }
  ) =>
    request<Grievance>(`/api/grievances/${id}/assign`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  correctCategory: (token: string, id: string, payload: { category_id: string; reason: string }) =>
    request<Grievance>(`/api/grievances/${id}/category`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  updateStatus: (
    token: string,
    id: string,
    payload: {
      status: string;
      resolution_text?: string;
      after_attachment_id?: string;
      after_image_url?: string;
      /** A supervisor accepts a repair without the photos that the rules ask for. */
      proof_exception?: string;
    }
  ) =>
    request<Grievance>(`/api/grievances/${id}/status`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  addBeforePhoto: (token: string, id: string, attachment_id: string) =>
    request<Grievance>(`/api/grievances/${id}/before-photo`, token, { method: "POST", body: JSON.stringify({ attachment_id }) }),

  uploadMedia: (token: string, file: File, hideIdentity: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("hide_identity", String(hideIdentity));
    return request<{
      attachment_id: string;
      content_type: string;
      byte_size: number;
      exif_stripped: boolean;
    }>(
      "/api/media/upload",
      token,
      { method: "POST", body: form }
    );
  },

  fetchGrievanceMediaBlob: async (
    token: string,
    grievanceId: string,
    kind: "before" | "after",
    signal?: AbortSignal
  ): Promise<Blob | null> => {
    const res = await fetchWithAuthRetry(
      `/api/grievances/${encodeURIComponent(grievanceId)}/media/${kind}`,
      token,
      { method: "GET", signal }
    );
    if (res.status === 404) {
      return null;
    }
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
    }
    return await res.blob();
  },

  createWorkOrder: (
    token: string,
    payload: { grievance_id: string; department_id?: string; notes: string }
  ) =>
    request<WorkOrder>("/api/work-orders", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDuplicates: (token: string) =>
    request<DuplicateGroup[]>("/api/admin/duplicates", token),

  updateDuplicateGroup: (token: string, groupId: string, status: "CONFIRMED" | "DISMISSED") =>
    request<DuplicateGroup>(`/api/admin/duplicates/${groupId}`, token, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  /** The case stays as it is; it only leaves the group. */
  removeFromGroup: (token: string, groupId: string, grievanceId: string) =>
    request<Grievance>(`/api/admin/duplicates/${groupId}/cases/${grievanceId}`, token, { method: "DELETE" }),

  getSlaAlerts: (token: string) =>
    request<{
      alerts: Grievance[];
      historical_category_stats: Record<
        string,
        { total_cases: number; resolved_cases: number; breached_cases: number; breach_rate: number; avg_resolution_days: number }
      >;
    }>("/api/admin/sla-alerts", token),

  getWorkOrders: (token: string) =>
    request<WorkOrder[]>("/api/admin/work-orders", token),

  getNotifications: (token: string) =>
    request<NotificationOutboxItem[]>("/api/admin/notifications", token),

  getHotspots: (token: string) =>
    request<HotspotTaluka[]>("/api/admin/hotspots", token),

  getAuditLogs: (token: string, grievanceId?: string) =>
    request<{ chain_valid: boolean; count: number; logs: AuditLogEntry[] }>(
      `/api/audit-logs${grievanceId ? `?grievance_id=${encodeURIComponent(grievanceId)}` : ""}`,
      token
    ),

  runDemoScenarios: (token: string) =>
    request<{
      created_count: number;
      scenarios?: Array<{ scenario: string; grievance: Grievance }>;
    }>("/api/admin/demo-scenarios", token, {
      method: "POST",
    }),

  getProof: (token: string, before?: number) => request<Proof>(`/api/admin/proof${before ? `?before=${before}` : ""}`, token),
  checkSeal: (token: string, code: string) =>
    request<{ known: false } | { known: true; entry_id: number; created_at: string; lines_since: number; intact: boolean }>(
      `/api/admin/proof/seal?code=${encodeURIComponent(code)}`,
      token
    ),
  tryToTamper: (token: string, wish: { entry_id: number; how: TamperHow; words: string }) =>
    request<Tampered>("/api/admin/proof/tamper", token, { method: "POST", body: JSON.stringify(wish) }),
  tryOtherRules: (token: string, rules: { sure_from: number | null; person_first: string }) =>
    request<Replay>("/api/admin/proof/rules", token, { method: "POST", body: JSON.stringify(rules) }),

  getDrill: (token: string) => request<Drill>("/api/admin/drill", token),
  startDrill: (token: string, wish: { cases: number; unrepaired: number; own_report: string; with_ai: boolean }) =>
    request<Drill>("/api/admin/drill", token, { method: "POST", body: JSON.stringify(wish) }),

  getFullDossier: (token: string, grievanceId: string) =>
    request<FullTicketDossier>(`/api/admin/grievances/${grievanceId}/full`, token),

  getAnalytics: (token: string) =>
    request<CommandAnalytics>("/api/admin/analytics", token),

  sendCitizenOutreach: (
    token: string,
    grievanceId: string,
    payload: {
      channels: Array<"whatsapp" | "sms" | "voice_call" | "email">;
      custom_message?: string;
    }
  ) =>
    request<{ grievance_id: string; dispatched: NotificationOutboxItem[]; already_sent?: boolean }>(
      `/api/grievances/${grievanceId}/notify`,
      token,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  getOutreachStatus: (token: string) =>
    request<OutreachStatusResponse>("/api/admin/outreach-status", token),

  getVoicePreview: (token: string, grievanceId: string, customMessage?: string) => {
    const qs = customMessage?.trim()
      ? `?custom_message=${encodeURIComponent(customMessage.trim())}`
      : "";
    return request<VoicePreviewResponse>(
      `/api/admin/grievances/${grievanceId}/voice-preview${qs}`,
      token
    );
  },

  synthesizeVoiceAudio: async (
    token: string,
    payload: { text: string; language?: "en" | "mr" | "hi" }
  ): Promise<Blob> => {
    const res = await fetchWithAuthRetry("/api/tts", token, {
      method: "POST",
      body: JSON.stringify({ text: payload.text, language: payload.language || "en" }),
    });
    if (!res.ok) {
      throw new Error("Voice is not available right now. You can still read the script.");
    }
    return await res.blob();
  },

  askAssistant: (
    token: string,
    payload: {
      question: string;
      active_grievance_id?: string | null;
      history?: Array<{ role: "user" | "assistant"; content: string }>;
    }
  ) =>
    request<CommandAssistantResponse>("/api/admin/assistant", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  /** Only the district supervisor may read these; a department desk gets a 403. */
  getSupervisorAlerts: (token: string) => request<SupervisorAlert[]>("/api/admin/supervisor-alerts", token),

  acknowledgeAlert: (token: string, alertId: string) =>
    request<SupervisorAlert>(`/api/admin/supervisor-alerts/${alertId}/acknowledge`, token, { method: "POST" }),

  retryMessage: (token: string, id: string) =>
    request<{ status: string }>(`/api/admin/notifications/${id}/retry`, token, { method: "POST" }),

  retryWorkOrder: (token: string, id: string) =>
    request<{ dispatch_status: string }>(`/api/admin/work-orders/${id}/retry`, token, { method: "POST" }),

  releaseWorkOrder: (token: string, id: string) =>
    request<{ dispatch_status: string }>(`/api/admin/work-orders/${id}/release`, token, { method: "POST" }),

  runSlaSweep: (token: string) =>
    request<SlaSweepResponse>("/api/admin/sla-sweep", token, {
      method: "POST",
    }),
};

export function subscribeAdminEvents(
  getToken: () => string | null,
  handlers: {
    onEvent: (event: AdminLiveEvent) => void;
    onStatusChange?: (status: LiveStreamStatus) => void;
  }
): () => void {
  const controller = new AbortController();
  let retryDelayMs = 1500;

  const sleep = (ms: number) =>
    new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, ms);
      controller.signal.addEventListener("abort", () => {
        clearTimeout(timer);
        resolve();
      }, { once: true });
    });

  const consumeStream = async () => {
    while (!controller.signal.aborted) {
      const activeToken = getToken();
      if (!activeToken) {
        await sleep(1000);
        continue;
      }

      handlers.onStatusChange?.(retryDelayMs > 1500 ? "reconnecting" : "connecting");
      // The server says something at least every 20 seconds. A line that stays silent longer is dead, also when the
      // browser did not notice, for example after the computer slept or changed its network.
      const line = new AbortController();
      const hangUp = () => line.abort();
      controller.signal.addEventListener("abort", hangUp, { once: true });
      let silence = setTimeout(hangUp, 45_000);
      try {
        const res = await fetchWithAuthRetry("/api/admin/events", activeToken, {
          method: "GET",
          headers: { Accept: "text/event-stream" },
          signal: line.signal,
        });
        if (!res.ok || !res.body) {
          throw new Error(`SSE HTTP ${res.status}`);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (!controller.signal.aborted) {
          const { done, value } = await reader.read();
          if (done) break;
          clearTimeout(silence);
          silence = setTimeout(hangUp, 45_000);
          buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

          let boundary = buffer.indexOf("\n\n");
          while (boundary !== -1) {
            const rawBlock = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            boundary = buffer.indexOf("\n\n");

            if (!rawBlock.trim()) continue;
            const dataLines: string[] = [];
            for (const line of rawBlock.split("\n")) {
              if (line.startsWith(":") || !line.startsWith("data:")) continue;
              dataLines.push(line.slice(5).trimStart());
            }
            if (!dataLines.length) continue;

            try {
              const parsed = JSON.parse(dataLines.join("\n")) as AdminLiveEvent;
              if (parsed.type === "connected") {
                retryDelayMs = 1500;
                handlers.onStatusChange?.("live");
              } else {
                handlers.onStatusChange?.("live");
                handlers.onEvent(parsed);
              }
            } catch {
              // Ignore malformed partial frames cleanly
            }
          }
        }
      } catch {
        if (controller.signal.aborted) break;
      } finally {
        clearTimeout(silence);
        controller.signal.removeEventListener("abort", hangUp);
      }

      if (controller.signal.aborted) break;
      handlers.onStatusChange?.("reconnecting");
      await sleep(retryDelayMs);
      retryDelayMs = Math.min(15000, retryDelayMs * 2);
    }
  };

  void consumeStream();
  return () => controller.abort();
}
