import type { District } from "../i18n/translations";
import { Platform } from "react-native";
import { GUIDED } from "../guided";
import { photoPart } from "./photoPart";

export const PRODUCTION_COMMAND_CENTRE_URL = "https://nivaran.3.105.246.159.sslip.io";

export function getDefaultApiBaseUrl(): string {
  const envUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
  // The website passes /api on to the server itself, so the browser needs no other address.
  const guided = GUIDED ? "/api/demo" : "";
  if (envUrl === "same-origin") return `${window.location.origin}${guided}`;
  if (envUrl) return `${envUrl}${guided}`;
  return PRODUCTION_COMMAND_CENTRE_URL;
}

export interface CategoryItem {
  category_id: string;
  category: string;
  subcategory: string;
  responsible_department_id: string;
  responsible_department: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  default_priority: string;
  auto_resolution_allowed: boolean;
}

export interface CitizenGrievance {
  grievance_id: string;
  anonymized_alias: string | null;
  image_url?: string | null;
  before_media_version?: string | null;
  ai_image_assessment?: string | null;
  after_image_url?: string | null;
  after_media_version?: string | null;
  ai_verification_assessment?: string | null;
  category_id: string;
  department_id: string;
  broad_location_taluka: string;
  broad_location_locality: string;
  location_precision: string;
  priority: string;
  status: string;
  sensitive: boolean;
  identity_hiding: boolean;
  ai_summary: string;
  policy_gate_reason: string;
  sla_days: number;
  due_at: string;
  sla_alert_status: string;
  resolution_actor: string;
  resolution_text: string | null;
  dispute_reason: string | null;
  dispute_count: number;
  /** The level that has the open appeal, and until when. */
  appeal?: { role: "department_officer" | "grievance_officer" | "district_head"; due_at: string } | null;
  langfuse_trace_url: string | null;
  created_at: string;
}

export type AppealReason = "not_done" | "partly" | "wrong_note" | "came_back";

export interface CitizenAuthTokenResponse {
  access_token: string;
  token_type: string;
  role: "citizen" | "officer";
  display_name: string;
  auth_type: "registered" | "unverified" | "anonymous" | "officer";
  is_anonymous: boolean;
}

export interface ChatMessage {
  id: string;
  from: "me" | "helper";
  at: string;
  text: string;
  /** What the voice reads, when that is more than the text. */
  say?: string | null;
  voice: boolean;
  photo: boolean;
  /** Only the buttons of the last message still count. */
  buttons: { id: string; label: string }[];
  /** The helper wants the phone's place. */
  needs?: "location" | null;
  help: { number: string; label: string }[];
  draft?: {
    what: string;
    place: string;
    taluka: string;
    since: string;
    photo: boolean;
    name_hidden: boolean;
    private: boolean;
    /** The official type, in the person's language. Empty: not clear yet, or private. An older server leaves these out. */
    kind?: string;
    urgency?: "" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
    missing?: ("place" | "since")[];
    /** Of a separate public request: every word that the office will read. */
    sent?: string;
  } | null;
  case?: {
    grievance_id: string;
    stage: "received" | "working" | "fixed" | "closed" | "reopened";
    service: string;
    /** A date in words, in the person's language. */
    due: string;
    /** The same date for counting the days. An older server leaves it out. */
    due_at?: string;
    late: boolean;
    /** It was a question, answered from the official list. */
    answered: boolean;
  } | null;
}

export interface ChatBody {
  /** The same id again is the same message: the server answers it once and files nothing twice. */
  message_id: string;
  language: "en" | "mr" | "hi";
  speak: boolean;
  text?: string;
  audio_base64?: string;
  audio_mime_type?: string;
  audio_seconds?: number;
  attachment_id?: string;
  /** The person allowed the AI to look at this photo. Left out, the photo is only kept as proof. */
  describe_photo?: boolean;
  button?: string;
  lat?: number;
  lng?: number;
  place_refused?: boolean;
}

export interface ChatTurn {
  messages: ChatMessage[];
  speech: { audio_base64: string; mime_type: string } | null;
}

export interface CitizenAuthBridge {
  onUnauthorized: (originSessionId: number) => void;
  resolveSessionId: (requestToken: string | null) => number;
}

/** What went wrong, so each language can say it in its own words. */
export type ErrorKind = "offline" | "session" | "wrongCode" | "badPhone" | "tooMany" | "badPhoto" | "changed" | "server" | "other";

export class ApiError extends Error {
  constructor(
    readonly kind: ErrorKind,
    /** The server's own sentence, in English. Empty when it sent nothing a person can read. */
    message = ""
  ) {
    super(message);
  }
}

let onServerReachable: ((reachable: boolean) => void) | null = null;

/** Tells the app whether the last request reached the server, so it can show or hide the offline banner. */
export function watchConnection(listener: (reachable: boolean) => void): () => void {
  onServerReachable = listener;
  return () => {
    if (onServerReachable === listener) onServerReachable = null;
  };
}

let citizenAuthBridge: CitizenAuthBridge | null = null;

export function registerCitizenAuthBridge(bridge: CitizenAuthBridge | null): () => void {
  citizenAuthBridge = bridge;
  return () => {
    if (citizenAuthBridge === bridge) {
      citizenAuthBridge = null;
    }
  };
}

async function fetchWithCitizenSession(
  baseUrl: string,
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<Response> {
  const requiresSessionTracking = Boolean(token) && !path.startsWith("/api/auth/");
  let originBridge: CitizenAuthBridge | null = null;
  let originSessionId = -1;
  if (requiresSessionTracking) {
    originBridge = citizenAuthBridge;
    if (!originBridge) {
      throw new Error("Citizen session handler is not initialized yet.");
    }
    originSessionId = originBridge.resolveSessionId(token);
  }
  const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(`${baseUrl.replace(/\/$/, "")}${path}`, { ...init, headers }).catch((err: unknown) => {
    if (init.signal?.aborted) throw err;
    onServerReachable?.(false);
    throw new ApiError("offline");
  });
  onServerReachable?.(true);
  if (
    res.status === 401 &&
    requiresSessionTracking &&
    originBridge &&
    citizenAuthBridge === originBridge
  ) {
    originBridge.onUnauthorized(originSessionId);
  }
  return res;
}

/** `kinds` says what a status means for this one request, for example 401 while checking a code. */
async function readError(res: Response, kinds: Partial<Record<number, ErrorKind>> = {}): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as { detail?: unknown } | null;
  const message = typeof body?.detail === "string" ? body.detail.trim() : "";
  const usual: Partial<Record<number, ErrorKind>> = { 401: "session", 409: "changed", 429: "tooMany" };
  const kind = kinds[res.status] ?? usual[res.status] ?? (res.status >= 500 ? "server" : "other");
  // A 500 or 502 has no sentence meant for a citizen; a 503 explains itself.
  return new ApiError(kind, res.status === 500 || res.status === 502 ? "" : message);
}

export function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(String(reader.result || "").split(",").pop() ?? "");
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

async function apiRequest<T>(
  baseUrl: string,
  path: string,
  token: string | null,
  init: RequestInit = {},
  errorKinds?: Partial<Record<number, ErrorKind>>
): Promise<T> {
  const res = await fetchWithCitizenSession(baseUrl, path, token, init);
  if (!res.ok) {
    throw await readError(res, errorKinds);
  }
  return (await res.json()) as T;
}

export interface OpenQuestion {
  grievance_id: string;
  question: string;
  prompt: string;
  since: string;
  reminders: { number: number; sent_at: string; text: string }[];
}

/** What a person says about themselves to find schemes. It is kept on the device only. */
export interface SchemeAbout {
  age?: number;
  gender?: "woman" | "man" | "other";
  area?: "village" | "town";
  work?: "farmer" | "vendor" | "artisan" | "student" | "other";
  home?: "own" | "none" | "rent";
  income?: "21k" | "250k" | "more";
  bpl?: "yes" | "no";
  category?: "sc" | "other";
  life?: ("pregnant" | "small_child" | "widow" | "disabled" | "ill" | "earner_lost")[];
}
type InAll = Record<"en" | "mr" | "hi", string>;
export interface Scheme {
  id: string;
  icon: string;
  group: "farming" | "work" | "home" | "health" | "pension" | "study";
  name: InAll;
  gives: InAll;
  who: InAll;
  how: InAll;
  source_url: string;
  apply_url: string;
  changed_at: string | null;
}
export interface SchemeList {
  checked_on: string;
  read_at: string | null;
  new: { url: string; title: string; found_at: string }[];
  schemes: Scheme[];
}
/** Decided by fixed rules on the server. "ask": something is still open. */
export interface SchemeFit {
  id: string;
  fit: "likely" | "ask" | "no";
  missing: (keyof SchemeAbout)[];
}
export interface SchemeAnswer {
  question: string;
  text: string;
  cards: SchemeFit[];
  next: keyof SchemeAbout | null;
}

export const citizenApi = {
  getSchemes: (baseUrl: string) => apiRequest<SchemeList>(baseUrl, "/api/schemes", null),

  matchSchemes: (baseUrl: string, token: string, about: SchemeAbout) =>
    apiRequest<{ results: SchemeFit[]; next: keyof SchemeAbout | null }>(baseUrl, "/api/schemes/match", token, { method: "POST", body: JSON.stringify(about) }),

  askSchemes: async (
    baseUrl: string,
    token: string,
    body: {
      question?: string;
      audio_base64?: string;
      audio_mime_type?: string;
      audio_seconds?: number;
      language: "en" | "mr" | "hi";
      about: SchemeAbout;
      history: { who: "me" | "helper"; text: string }[];
      scheme_id?: string;
    }
  ): Promise<SchemeAnswer> => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 50_000);
    try {
      return await apiRequest<SchemeAnswer>(baseUrl, "/api/schemes/ask", token, { method: "POST", body: JSON.stringify(body), signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  },

  checkHealth: (baseUrl: string) =>
    apiRequest<{ status: string; mode?: string }>(baseUrl, "/api/health", null),

  getDistrict: (baseUrl: string) => apiRequest<District>(baseUrl, "/api/district", null),

  getCategories: (baseUrl: string) =>
    apiRequest<CategoryItem[]>(baseUrl, "/api/categories", null),

  /** `code_sent`: ask for the code. `signed_in`: this server cannot send codes, so the number stays unchecked. */
  startCitizen: (baseUrl: string, payload: { phone: string; name?: string }) =>
    apiRequest<{ status: "code_sent" | "signed_in"; session: CitizenAuthTokenResponse | null }>(
      baseUrl,
      "/api/auth/citizen/start",
      null,
      { method: "POST", body: JSON.stringify(payload) },
      { 400: "badPhone", 422: "badPhone" }
    ),

  verifyCitizenOtp: (
    baseUrl: string,
    payload: { phone: string; code: string; name?: string }
  ) =>
    apiRequest<CitizenAuthTokenResponse>(
      baseUrl,
      "/api/auth/citizen/otp/verify",
      null,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      { 401: "wrongCode", 422: "wrongCode" }
    ),

  signInAnonymous: (baseUrl: string) =>
    apiRequest<CitizenAuthTokenResponse>(baseUrl, "/api/auth/citizen/anonymous", null, {
      method: "POST",
    }),

  uploadImage: async (
    baseUrl: string,
    token: string,
    uri: string,
    mimeType: string,
    hideIdentity: boolean
  ): Promise<{
    attachment_id: string;
    content_type: string;
    byte_size: number;
    exif_stripped: boolean;
  }> => {
    const normalizedMime = (mimeType || "image/jpeg").toLowerCase();
    const ext =
      normalizedMime === "image/png"
        ? "png"
        : normalizedMime === "image/webp"
          ? "webp"
          : "jpg";
    const form = new FormData();
    const photo = await photoPart(uri, `complaint.${ext}`, normalizedMime);
    if (Platform.OS === "web") form.append("file", photo, `complaint.${ext}`);
    else form.append("file", photo);
    form.append("hide_identity", String(hideIdentity));
    return apiRequest(
      baseUrl,
      "/api/media/upload",
      token,
      {
        method: "POST",
        body: form,
      },
      { 400: "badPhoto", 413: "badPhoto", 415: "badPhoto", 422: "badPhoto" }
    );
  },

  getGrievanceMediaUrl: (
    baseUrl: string,
    grievanceId: string,
    kind: "before" | "after"
  ): string =>
    `${baseUrl.replace(/\/$/, "")}/api/grievances/${encodeURIComponent(grievanceId)}/media/${kind}`,

  fetchGrievanceMediaBlob: async (
    baseUrl: string,
    token: string,
    grievanceId: string,
    kind: "before" | "after",
    signal?: AbortSignal
  ): Promise<Blob | null> => {
    const res = await fetchWithCitizenSession(
      baseUrl,
      `/api/grievances/${encodeURIComponent(grievanceId)}/media/${kind}`,
      token,
      { method: "GET", signal }
    );
    if (res.status === 404) {
      return null;
    }
    if (!res.ok) {
      throw await readError(res);
    }
    return await res.blob();
  },

  sendChat: async (baseUrl: string, token: string, body: ChatBody): Promise<ChatTurn> => {
    // A weak connection can hang for minutes. Give up, and send the same message again.
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 45_000);
    try {
      return await apiRequest<ChatTurn>(baseUrl, "/api/chat", token, {
        method: "POST",
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } finally {
      clearTimeout(timer);
    }
  },

  readChat: (baseUrl: string, token: string, language: string) =>
    apiRequest<{ messages: ChatMessage[] }>(baseUrl, `/api/chat?language=${language}`, token),

  eraseChat: async (baseUrl: string, token: string): Promise<void> => {
    const res = await fetchWithCitizenSession(baseUrl, "/api/chat", token, { method: "DELETE" });
    if (!res.ok) throw await readError(res);
  },

  getMyGrievances: (baseUrl: string, token: string) =>
    apiRequest<CitizenGrievance[]>(baseUrl, "/api/grievances/my", token),

  /** The questions on the own complaints that nobody has answered yet, with the reminders of 24 and 72 hours. */
  getOpenQuestions: (baseUrl: string, token: string) =>
    apiRequest<OpenQuestion[]>(baseUrl, "/api/extensions/silence/mine", token),

  disputeOrConfirm: (
    baseUrl: string,
    token: string,
    grievanceId: string,
    payload: { action: "confirm" | "dispute"; reason?: string; reason_code?: AppealReason }
  ) =>
    apiRequest<CitizenGrievance>(baseUrl, `/api/grievances/${grievanceId}/dispute`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  /** The server's voice. Null when it has none right now: then the phone reads the text itself. */
  speak: async (
    baseUrl: string,
    token: string,
    payload: { text: string; language: "en" | "mr" | "hi" }
  ): Promise<{ base64: string; mimeType: string } | null> => {
    const res = await fetchWithCitizenSession(baseUrl, "/api/tts", token, { method: "POST", body: JSON.stringify(payload) });
    if (!res.ok) return null;
    const blob = await res.blob();
    return blob.size ? { base64: await blobToBase64(blob), mimeType: res.headers.get("content-type") || "audio/mpeg" } : null;
  },
};
