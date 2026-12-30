import type { Officer, Role } from "./api";
import { GUIDED } from "./guided";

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
  | "logins"
  | "drill"
  | "proof"
  | "rules"
  | "extensions";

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
  drill: "Department drill",
  proof: "Check it yourself",
  rules: "Rules",
  extensions: "Extensions",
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

/** The drill makes up cases. The server refuses it on a live system, so its page is only offered on the computer for tests. */
const ON_THIS_COMPUTER = ["localhost", "127.0.0.1"].includes(window.location.hostname);

/** Only the pages that a role needs. This keeps the screen simple; what may be read and done is decided by the server. */
export function pagesOf(officer: Officer): AdminTab[] {
  const may = (word: Officer["may"][number]) => officer.may.includes(word);
  const pages: AdminTab[] = [
    "overview",
    "queue",
    ...(may("groups") ? (["duplicates"] as const) : []),
    "sla",
    ...(may("supervise") ? (["teams"] as const) : []),
    "map",
    "assistant",
    ...(may("supervise") ? (["outreach"] as const) : []),
    ...(may("accounts") ? (["logins"] as const) : []),
    ...(may("supervise") ? (["rules", "history", "audit", "proof"] as const) : []),
    ...(may("supervise") && ON_THIS_COMPUTER ? (["drill"] as const) : []),
    ...(may("supervise") ? (["extensions"] as const) : []),
    "guide",
  ];
  // What one visitor changes there would change the guided demo for all others.
  return GUIDED ? pages.filter((page) => !["logins", "rules", "drill", "extensions"].includes(page)) : pages;
}
