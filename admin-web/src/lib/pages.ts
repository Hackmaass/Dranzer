import type { Officer, Role } from "./api";

export type AdminTab =
  | "overview"
  | "assistant"
  | "outreach"
  | "queue"
  | "teams"
  | "duplicates"
  | "sla"
  | "map"
  | "history"
  | "audit"
  | "guide"
  | "logins";

export const TAB_TITLES: Record<AdminTab, string> = {
  overview: "Dashboard",
  queue: "Complaints",
  duplicates: "Similar reports",
  sla: "Delays",
  teams: "Officers and teams",
  map: "District map",
  assistant: "Ask the assistant",
  outreach: "Calls and messages",
  logins: "Logins",
  history: "Past cases and policies",
  audit: "Decision log",
  guide: "How this works",
};

/** The first page of each role has its own name. */
const HOME: Record<Role, string> = {
  district_head: "District overview",
  grievance_officer: "Sorting desk",
  tahsildar: "My taluka",
  department_officer: "My department",
  field_worker: "My work",
};

export const titleOf = (tab: AdminTab, officer: Officer): string =>
  tab === "overview" ? HOME[officer.role] : TAB_TITLES[tab];

/** Only the pages that a role needs. This keeps the screen simple; what may be read and done is decided by the server. */
export function pagesOf(officer: Officer): AdminTab[] {
  const may = (word: Officer["may"][number]) => officer.may.includes(word);
  return [
    "overview",
    "queue",
    ...(may("groups") ? (["duplicates"] as const) : []),
    "sla",
    ...(may("supervise") ? (["teams"] as const) : []),
    "map",
    "assistant",
    ...(may("supervise") ? (["outreach"] as const) : []),
    ...(may("accounts") ? (["logins"] as const) : []),
    ...(may("supervise") ? (["history", "audit"] as const) : []),
    "guide",
  ];
}
