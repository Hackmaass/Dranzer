import type { District } from "../i18n/translations";
import { Platform } from "react-native";

export const PRODUCTION_COMMAND_CENTRE_URL = "https://nivaran.3.105.246.159.sslip.io";

export function getDefaultApiBaseUrl(): string {
  const envUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
  if (envUrl) return envUrl;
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

export interface IntakeDraftResponse {
  detected_language: string;
  transcript_text: string;
  english_complaint_text: string;
  suggested_category_id: string;
  suggested_category: string;
  suggested_subcategory: string;
  broad_location_taluka: string;
  broad_location_locality: string;
  geo_lat: number | null;
  geo_lng: number | null;
  urgency: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  sentiment: string;
  confidence_score: number;
  missing_details: string[];
  ai_summary: string;
  ai_image_assessment: string | null;
  requires_human_review_preview: boolean;
  identity_hiding_preview: boolean;
  draft_token?: string | null;
  /** One short question when the complaint is unclear. Asked once. */
  follow_up_question?: string | null;
  /** Official answer when the citizen only asked who handles something or how long it takes. */
  answer_preview?: string | null;
  advisory_disclaimer: string;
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
  langfuse_trace_url: string | null;
  created_at: string;
}

export interface CitizenAuthTokenResponse {
  access_token: string;
  token_type: string;
  role: "citizen" | "officer";
  display_name: string;
  auth_type: "registered" | "anonymous" | "officer";
  is_anonymous: boolean;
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

/** Tells the app when any request fails to reach the server, so it can show the offline banner. */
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

/** The server has no voice right now: the phone should read this text itself. */
export class SpeechUnavailableError extends Error {
  constructor(readonly text: string) {
    super("SPEECH_UNAVAILABLE");
  }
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

export const citizenApi = {
  checkHealth: (baseUrl: string) =>
    apiRequest<{ status: string; mode?: string }>(baseUrl, "/api/health", null),

  getDistrict: (baseUrl: string) => apiRequest<District>(baseUrl, "/api/district", null),

  getCategories: (baseUrl: string) =>
    apiRequest<CategoryItem[]>(baseUrl, "/api/categories", null),

  startCitizenOtp: (baseUrl: string, payload: { phone: string }) =>
    apiRequest<{ status: "pending"; message: string }>(
      baseUrl,
      "/api/auth/citizen/otp/start",
      null,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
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
    if (Platform.OS === "web") {
      const resp = await fetch(uri);
      const blob = await resp.blob();
      form.append("file", blob, `complaint.${ext}`);
    } else {
      form.append("file", {
        uri,
        name: `complaint.${ext}`,
        type: normalizedMime,
      } as unknown as Blob);
    }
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

  createIntakeDraft: (
    baseUrl: string,
    token: string,
    payload: {
      complaint_text: string;
      language: "en" | "mr" | "hi" | "auto";
      taluka?: string;
      locality?: string;
      geo_lat?: number | null;
      geo_lng?: number | null;
      attachment_id?: string | null;
      audio_base64?: string | null;
      audio_mime_type?: string | null;
      audio_seconds?: number;
      follow_up_answer?: string;
      anonymous: boolean;
    }
  ) =>
    apiRequest<IntakeDraftResponse>(baseUrl, "/api/grievances/intake-draft", token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  submitConfirmedGrievance: (
    baseUrl: string,
    token: string,
    payload: {
      raw_complaint_text: string;
      english_complaint_text: string;
      original_language: string;
      category_id: string;
      broad_location_taluka: string;
      broad_location_locality: string;
      geo_lat: number | null;
      geo_lng: number | null;
      attachment_id: string | null;
      ai_image_assessment: string | null;
      audio_base64?: string | null;
      audio_mime_type?: string | null;
      sentiment: string;
      confidence_score: number;
      draft_token?: string | null;
      anonymous: boolean;
      citizen_name?: string;
      citizen_phone?: string;
      confirmed_by_citizen: boolean;
    },
    idempotencyKey: string
  ) =>
    apiRequest<CitizenGrievance>(baseUrl, "/api/grievances", token, {
      method: "POST",
      // Pressing Send twice, or retrying after a lost connection, never files two complaints.
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }),

  getMyGrievances: (baseUrl: string, token: string) =>
    apiRequest<CitizenGrievance[]>(baseUrl, "/api/grievances/my", token),

  disputeOrConfirm: (
    baseUrl: string,
    token: string,
    grievanceId: string,
    payload: { action: "confirm" | "dispute"; reason?: string }
  ) =>
    apiRequest<CitizenGrievance>(baseUrl, `/api/grievances/${grievanceId}/dispute`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  synthesizeTts: async (
    baseUrl: string,
    token: string,
    payload: { text: string; language: "en" | "mr" | "hi" }
  ): Promise<{ bytes: ArrayBuffer; contentType: string }> => {
    const res = await fetchWithCitizenSession(baseUrl, "/api/tts", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (res.status === 503) {
      const body = (await res.json().catch(() => null)) as { detail?: { text?: string } } | null;
      throw new SpeechUnavailableError(body?.detail?.text || payload.text);
    }
    if (!res.ok) {
      throw await readError(res);
    }
    const bytes = await res.arrayBuffer();
    const contentType = res.headers.get("content-type") || "audio/mpeg";
    return { bytes, contentType };
  },
};
