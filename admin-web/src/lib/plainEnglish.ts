import type { Category, Department, Grievance } from "./api";

const LANG_NAMES: Record<string, string> = {
  mr: "Marathi",
  hi: "Hindi",
  en: "English",
};

export function formatLanguagePlain(code: string | null | undefined): string {
  if (!code) return "English";
  return LANG_NAMES[code.toLowerCase()] || code.toUpperCase();
}

export function formatActorPlain(actor: string | null | undefined): string {
  switch (actor) {
    case "AI_SYSTEM":
      return "Handled automatically by AI Assistant";
    case "HUMAN_OFFICER":
      return "Handled by Duty Officer";
    case "CITIZEN":
      return "Updated by Citizen";
    case "NOT_RESOLVED":
    case "PENDING":
    default:
      return "Awaiting Officer Review";
  }
}

/** Routed and dispatched by policy without an officer. The repair itself may still be pending. */
export function isAutoRouted(g: Grievance): boolean {
  return (
    g.ai_auto_closed ||
    g.status === "Auto-Resolved" ||
    (g.policy_gate_reason || "").startsWith("AUTO_WORKFLOW_APPROVED")
  );
}

/** Colour only where someone has to act: amber for reopened, red for escalated. */
export function formatStatusBadge(status: string): { label: string; className: string } {
  switch (status) {
    case "In Review":
      return { label: "Waiting for you", className: "bg-slate-100 text-slate-800" };
    case "In Progress":
      return { label: "Work started", className: "bg-brand-100 text-brand-700" };
    case "Auto-Resolved":
      return { label: "Question answered, citizen to accept", className: "bg-brand-100 text-brand-700" };
    case "Resolved":
      return { label: "Fixed, citizen to confirm", className: "bg-brand-100 text-brand-700" };
    case "Closed":
      return { label: "Closed", className: "bg-slate-100 text-slate-600" };
    case "Disputed":
      return { label: "Reopened by citizen", className: "bg-amber-50 text-amber-700" };
    case "Escalated":
      return { label: "Escalated", className: "bg-rose-50 text-rose-700" };
    default:
      return { label: status || "Submitted", className: "bg-slate-100 text-slate-800" };
  }
}

/** Short deadline for lists. Red once missed, amber in the last day. */
export function formatTimeLeft(g: Grievance): { text: string; className: string; open: boolean } {
  if (["Resolved", "Closed", "Auto-Resolved"].includes(g.status)) {
    return { text: "Done", className: "text-slate-600", open: false };
  }
  const hours = (new Date(g.due_at).getTime() - Date.now()) / 3_600_000;
  const size = Math.abs(hours);
  const amount =
    size < 48
      ? `${Math.max(1, Math.round(size))} hour${Math.round(size) > 1 ? "s" : ""}`
      : `${Math.round(size / 24)} days`;
  if (hours < 0) return { text: `${amount} overdue`, className: "text-rose-700", open: true };
  return {
    text: `${amount} left`,
    className: hours <= 24 ? "text-amber-700" : "text-slate-900",
    open: true,
  };
}

/** What the AI wrote is a help for the officer, never a fact. The same words everywhere. */
export const AI_LABEL = "AI suggestion, not verified";

/** One sentence: why does the case wait, or why did it not have to wait? */
export function whyHeld(g: Grievance): string {
  const reason = g.policy_gate_reason || "";
  if (g.status === "Disputed") return "The citizen says the problem is not fixed.";
  if (reason.includes("INTEGRITY_HOLD"))
    return "The complaint mentions a bribe or corruption. Read it before the department receives it.";
  if (reason.includes("SAFETY_SCREEN_HOLD"))
    return "The complaint mentions possible danger, so an officer must decide.";
  if (reason.includes("INFORMATION_ANSWERED")) return "A simple question. It was answered from the official list.";
  if (reason.includes("OFFICER_CORRECTED_CATEGORY")) return "An officer changed the category. Start the work when ready.";
  if (reason.includes("INTEGRITY_RELEASED")) return "The supervisor has read the complaint about a bribe and released it.";
  if (reason.includes("URGENT_REVIEW")) return "Somebody may need help right now, so an officer must look first.";
  if (g.sensitive) return "This is a sensitive complaint, so an officer must decide.";
  if (reason.includes("LOW_CONFIDENCE_HOLD")) return "The AI was not sure of the category. Please check it.";
  if (reason.includes("DUPLICATE_CLUSTER_ALERT")) return "Similar reports exist nearby. Check whether they are the same problem.";
  if (isAutoRouted(g)) return "Routine case. It was sent to the department automatically.";
  return "An officer needs to check this case.";
}

const MOODS: Record<string, string> = {
  Calm: "calm",
  Neutral: "calm",
  Concerned: "worried",
  Frustrated: "angry",
  Urgent: "needs help fast",
  Distressed: "very upset",
};
/** How the citizen sounds, as the AI heard it. */
export const moodOf = (g: Grievance): string => MOODS[g.sentiment ?? ""] ?? (g.sentiment || "not known").toLowerCase();

/** The warning about the deadline. Null while there is nothing to warn about. */
export function lateAlert(g: Grievance): { label: string; className: string } | null {
  if (!isLate(g)) return null;
  if (g.sla_alert_status === "BREACHED") return { label: "Deadline missed", className: "bg-rose-50 text-rose-700" };
  return {
    label: g.sla_alert_status === "ESCALATED" ? "Deadline is close" : "May run late",
    className: "bg-amber-50 text-amber-700",
  };
}

export const maybeNoComplaint = (g: Grievance): boolean => g.case_notes?.suggestion === "NOT_A_COMPLAINT";

export function formatLocationPlain(g: Grievance): {
  headline: string;
  privacyNote: string;
} {
  const area = `${g.broad_location_locality}, ${g.broad_location_taluka} Taluka`;
  if (g.identity_hiding || g.sensitive || g.location_precision === "TALUKA_CENTROID") {
    return {
      headline: area,
      privacyNote: "Identity Protected · Exact street pin hidden (Taluka center only)",
    };
  }
  return {
    headline: area,
    privacyNote: "Verified Civic Street Location",
  };
}

export function formatSlaPlain(g: Grievance): {
  headline: string;
  detail: string;
  toneClass: string;
} {
  const due = new Date(g.due_at);
  const diffHours = Math.round((due.getTime() - Date.now()) / (1000 * 60 * 60));
  const diffDays = Math.ceil(diffHours / 24);
  const dueStr = due.toLocaleDateString(undefined, { month: "short", day: "numeric" });

  let timeText = `Due ${dueStr} (${g.sla_days}-day rule)`;
  if (diffHours < 0) {
    timeText = `Overdue since ${dueStr}`;
  } else if (diffHours <= 24) {
    timeText = `Due within 24 hrs (${dueStr})`;
  } else {
    timeText = `Due in ${diffDays} days (${dueStr})`;
  }

  const riskPct = `${Math.round(g.sla_risk_score * 100)}%`;

  if (g.sla_alert_status === "BREACHED") {
    return {
      headline: "Deadline Missed — Immediate Action",
      detail: `${timeText} · Breach recorded`,
      toneClass: "bg-rose-700 text-white",
    };
  }
  if (g.sla_alert_status === "ESCALATED") {
    return {
      headline: "Urgent Escalation Active",
      detail: `${timeText} · ${riskPct} delay risk based on history`,
      toneClass: "bg-rose-100 text-rose-900 border border-rose-300",
    };
  }
  if (g.sla_alert_status === "AT_RISK") {
    return {
      headline: "Likely to Miss Deadline Soon",
      detail: `${timeText} · ${riskPct} historical delay risk`,
      toneClass: "bg-amber-100 text-amber-900 border border-amber-300",
    };
  }
  return {
    headline: "On Track",
    detail: `${timeText} · Low delay risk (${riskPct})`,
    toneClass: "bg-brand-50 text-brand-800 border border-brand-200",
  };
}

export function explainPolicyInPlainEnglish(g: Grievance, category?: Category): string {
  const reason = g.policy_gate_reason || "";
  const catName = category ? `${category.subcategory} (${category.category})` : g.category_id;

  if (reason.includes("CITIZEN_DISPUTE_REOPEN") || g.status === "Disputed") {
    return (
      `Citizen rejected the earlier closure (${g.dispute_count} dispute${
        g.dispute_count === 1 ? "" : "s"
      }). Auto-closure is locked off; requires manual inspection and field confirmation.`
    );
  }
  if (reason.includes("INFORMATION_ANSWERED")) {
    return (
      "A simple question, answered from the official department list after the citizen agreed. No work order is needed. " +
      "The citizen can still say that the answer did not help, and then an officer looks at it."
    );
  }
  if (reason.includes("MANDATORY_HUMAN_REVIEW") || g.sensitive) {
    return (
      `${catName} is flagged as sensitive / identity-protected in the Category Policy Master. ` +
      `Complainant details remain locked under alias ${g.anonymized_alias || "ANON"}, exact GPS is hidden ` +
      `at taluka level, and closure requires a duty officer.`
    );
  }
  if (reason.includes("DUPLICATE_CLUSTER_ALERT") || g.duplicate_group_id) {
    return (
      `Grouped with another active complaint in ${g.broad_location_taluka} within the 14-day window. ` +
      `All citizen tracking numbers remain separate; held for coordinated officer response.`
    );
  }
  if (reason.includes("LOW_CONFIDENCE_HOLD")) {
    return (
      `Classification certainty was ${(g.confidence_score * 100).toFixed(0)}% (under the 85% threshold), ` +
      `so routing is held for an officer to verify the department.`
    );
  }
  if (reason.includes("AUTO_WORKFLOW_APPROVED") || g.ai_auto_closed) {
    return (
      `Standard civic maintenance case (${catName}) passed policy checks at ${(
        g.confidence_score * 100
      ).toFixed(0)}% certainty with no duplicates. Work-order sent automatically; citizen can dispute if unresolved.`
    );
  }
  return reason || "Routed per Category Master policy settings.";
}

export function buildTicketStory(
  g: Grievance,
  category?: Category,
  department?: Department
): string {
  const lang = formatLanguagePlain(g.original_language);
  const sub = category?.subcategory || g.category_id;
  const deptName = department?.department_name || g.department_id;
  const loc = `${g.broad_location_locality}, ${g.broad_location_taluka}`;

  const reporter = g.identity_hiding
    ? `Confidential filing (${g.anonymized_alias || "ANON"})`
    : `Filed in ${lang} (${g.anonymized_alias || "Verified"})`;

  let statusNote = `Assigned to ${g.assigned_officer} (${deptName}).`;
  if (g.status === "Disputed") {
    statusNote =
      `Citizen reopened the case after initial closure` +
      `${g.dispute_reason ? `: "${g.dispute_reason}"` : "."} Pending ${deptName} review.`;
  } else if (g.sensitive || g.identity_hiding) {
    statusNote =
      `Identity and exact address withheld; auto-closure blocked. Held for ${deptName} duty officer.`;
  } else if (g.duplicate_group_id) {
    statusNote =
      `Linked to a duplicate incident group with individual IDs preserved. Pending ${deptName} review.`;
  } else if (g.status === "Auto-Resolved") {
    statusNote = "Simple question answered from the department directory; the citizen can accept or dispute it.";
  } else if (g.status === "Resolved" || g.status === "Closed") {
    statusNote = `Updated as ${g.status} by ${deptName}.`;
  }

  return `${reporter} for ${sub} at ${loc}. ${statusNote}`;
}

export interface TeamMemberDirectoryEntry {
  department: Department;
  primaryOfficer: string;
  suggestedOfficers: string[];
  handledCategories: Category[];
  openTickets: Grievance[];
  urgentCount: number;
}

export function buildTeamDirectory(
  departments: Department[],
  categories: Category[],
  queue: Grievance[]
): TeamMemberDirectoryEntry[] {
  const CLOSED = new Set(["Closed", "Resolved", "Auto-Resolved"]);
  return departments.map((dept) => {
    const handled = categories.filter((c) => c.responsible_department_id === dept.department_id);
    const assignees = Array.from(new Set(handled.map((c) => c.default_assignee).filter(Boolean)));
    const primary = assignees[0] || `${dept.department_name} - Duty Officer`;
    const shortDept = dept.department_name.replace(" Department", "");
    const extraRoles = [
      primary,
      `${shortDept} — Field Inspector`,
      `${shortDept} — Nodal Officer`,
      `${shortDept} — Escalation Lead`,
    ];
    const suggestedOfficers = Array.from(new Set([...assignees, ...extraRoles]));
    const openTickets = queue.filter(
      (g) => g.department_id === dept.department_id && !CLOSED.has(g.status)
    );
    const urgentCount = openTickets.filter(
      (g) =>
        g.priority === "CRITICAL" ||
        g.priority === "HIGH" ||
        g.sla_alert_status === "AT_RISK" ||
        g.sla_alert_status === "ESCALATED" ||
        g.status === "Disputed"
    ).length;

    return {
      department: dept,
      primaryOfficer: primary,
      suggestedOfficers,
      handledCategories: handled,
      openTickets,
      urgentCount,
    };
  });
}

/** The department has finished. The citizen may still have to confirm. */
export function isDone(g: Grievance): boolean {
  return ["Resolved", "Closed", "Auto-Resolved"].includes(g.status);
}

/** Late or likely to be late. A finished case keeps its old alert, but nobody has to act on it. */
export function isLate(g: Grievance): boolean {
  return !isDone(g) && g.sla_alert_status !== "NONE";
}

export function needsOfficerDecision(g: Grievance): boolean {
  return (
    isLate(g) ||
    g.status === "In Review" ||
    g.status === "Disputed" ||
    g.status === "Escalated" ||
    g.status === "Submitted"
  );
}

export function exportQueueBriefCsv(
  queue: Grievance[],
  catMap: Map<string, Category>,
  deptMap: Map<string, Department>
): void {
  // A citizen's words must never run as a spreadsheet formula, so those cells start with an apostrophe.
  const esc = (v: unknown) => `"${String(v ?? "").replace(/^(?=[=+\-@\t\r])/, "'").replace(/"/g, '""')}"`;
  const headers = [
    "Ticket ID",
    "Reporter Alias",
    "Category ID",
    "Issue Type",
    "Department",
    "Assigned Officer",
    "Taluka",
    "Locality",
    "Status",
    "Priority",
    "Sensitive",
    "SLA Status",
    "Due Date",
    "What Happened",
  ];
  const rows = queue.map((g) => {
    const c = catMap.get(g.category_id);
    const d = deptMap.get(g.department_id);
    return [
      g.grievance_id,
      g.anonymized_alias || "ANON",
      g.category_id,
      c?.subcategory || g.category_id,
      d?.department_name || g.department_id,
      g.assigned_officer,
      g.broad_location_taluka,
      g.broad_location_locality,
      g.status,
      g.priority,
      g.sensitive ? "Yes" : "No",
      g.sla_alert_status,
      g.due_at,
      buildTicketStory(g, c, d),
    ]
      .map(esc)
      .join(",");
  });
  const csv = [headers.join(","), ...rows].join("\n");
  const blob = new Blob(["\uFEFF" + csv], // The mark tells Excel to read Marathi and Hindi correctly.
    { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `nivaran-command-brief-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

const DELIVERY: Record<string, string> = {
  SIMULATED_SENT: "Test mode, not sent",
  SIMULATED: "Test mode, not sent",
  HELD_FOR_OFFICER: "Waiting for an officer",
  WITHHELD_SAFETY_LOCK: "Kept private",
  SKIPPED_ANONYMOUS: "Kept private",
  SKIPPED_NO_PHONE: "No phone number",
  SKIPPED_NO_EMAIL: "No email address",
  PENDING: "Sending",
  SENT: "Sent",
  DELIVERED: "Delivered",
  FAILED: "Failed",
  LIVE_SENT: "Sent",
  UNKNOWN: "No answer, it may have arrived",
  COMPLETED: "Work done",
  IN_APP: "Shown in the app",
  CALLING: "Calling now",
  ANSWERED: "Picked up",
  NOT_REACHED: "Nobody picked up",
};

/** The server stores SMS and calls under one code; the message text says which it was. */
export function formatChannel(channel: string, body = ""): string {
  if (body.startsWith("[SMS")) return "SMS";
  if (channel === "CALL" || body.startsWith("[Twilio Voice Call]")) return "Phone call";
  if (channel.startsWith("WHATSAPP")) return "WhatsApp";
  if (channel.startsWith("EMAIL")) return "Email";
  return "App";
}

/** Work orders and messages: say plainly when nothing really left the building. */
export function formatDelivery(status: string): string {
  if (DELIVERY[status]) return DELIVERY[status];
  if (status.startsWith("LIVE_FALLBACK_4")) return "Refused, not delivered";
  if (status.startsWith("LIVE_FALLBACK")) return "No clear answer, it may have arrived";
  if (/SIMULAT|MOCK/.test(status)) return "Test mode, not sent";
  const words = status.replace(/_/g, " ").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
