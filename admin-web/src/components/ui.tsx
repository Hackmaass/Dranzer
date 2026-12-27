import { useEffect, useRef } from "react";
import type { Category, Department, Grievance } from "../lib/api";
import { AI_LABEL, formatStatusBadge, formatTimeLeft, lateAlert, maybeNoComplaint, moodOf, whyHeld } from "../lib/plainEnglish";

const FIELD_WORDS = { given: "Given to", started: "At work:", done: "Says it is done:" };

/** The shared row for every list of cases. */
export function CaseRow({
  ticket,
  category,
  department,
  hideStatus = false,
  onOpen,
}: {
  ticket: Grievance;
  category?: Category;
  department?: Department;
  /** For lists where every row has the same status. */
  hideStatus?: boolean;
  onOpen: () => void;
}) {
  const time = formatTimeLeft(ticket);
  const status = formatStatusBadge(ticket.status);
  const late = lateAlert(ticket);
  const similar = ticket.linked_reports ?? 0;
  const critical = time.open && ticket.priority === "CRITICAL";
  return (
    <button
      type="button"
      data-case-row
      onClick={onOpen}
      className={`case-row ${critical ? "case-row--critical" : ""}`}
    >
      <span className="min-w-0">
        <span className="block text-base font-semibold leading-6 text-slate-900">
          {category?.subcategory || ticket.category_id}
        </span>
        <span className="block truncate text-sm leading-5 text-slate-600">
          {ticket.broad_location_locality}, {ticket.broad_location_taluka} ·{" "}
          {department?.department_name || ticket.department_id}
        </span>
        <span className="mt-2 line-clamp-2 max-w-[80ch] text-sm leading-5 text-slate-900">{ticket.ai_summary}</span>
        <span className="mt-0.5 block text-xs leading-5 text-slate-600">
          {AI_LABEL}
          {!ticket.ai_auto_closed && ` · ${Math.round(ticket.confidence_score * 100)}% sure`} · Mood: {moodOf(ticket)}
        </span>
        <span className="block text-xs leading-5 text-slate-600">Reason: {whyHeld(ticket)}</span>
        <span className="mt-2 flex flex-wrap items-center gap-2 empty:hidden">
          {(!hideStatus || ticket.status !== "In Review") && (
            <span className={`tag ${status.className}`}>{status.label}</span>
          )}
          {late && <span className={`tag ${late.className}`}>{late.label}</span>}
          {(similar > 0 || ticket.duplicate_group_id) && (
            <span className="tag border-slate-300 bg-white text-slate-700">
              {similar > 0 ? `${similar} similar ${similar === 1 ? "report" : "reports"}` : "Similar reports"}
            </span>
          )}
          {ticket.identity_hiding && (
            <span className="tag border-slate-300 bg-white text-slate-700">
              {ticket.sensitive ? "Identity protected" : "Anonymous"}
            </span>
          )}
          {maybeNoComplaint(ticket) && <span className="tag bg-amber-50 text-amber-700">Not a complaint?</span>}
          {ticket.field && time.open && (
            <span className={`tag ${ticket.field.state === "done" ? "bg-brand-100 text-brand-700" : "border-slate-300 bg-white text-slate-700"}`}>
              {FIELD_WORDS[ticket.field.state]} {ticket.field.name}
            </span>
          )}
        </span>
      </span>
      <span className="text-right">
        <span className={`block text-sm font-semibold tabular-nums ${time.className}`}>{time.text}</span>
        <span className={`block text-xs ${critical ? "text-rose-700" : "text-slate-600"}`}>
          {priorityLabel(ticket.priority)}
        </span>
      </span>
    </button>
  );
}

export function priorityLabel(priority: string): string {
  return `${priority.charAt(0)}${priority.slice(1).toLowerCase()} priority`;
}

/** Same height as a CaseRow, so nothing moves when the real rows arrive. */
export function CaseRowsSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading complaints" className="divide-y divide-slate-200">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex h-[188px] items-center justify-between px-6">
          <div className="space-y-3">
            <div className="skeleton h-4 w-56" />
            <div className="skeleton h-3 w-72 max-w-full" />
            <div className="skeleton h-3 w-96 max-w-full" />
            <div className="skeleton h-5 w-28" />
          </div>
          <div className="skeleton h-4 w-20" />
        </div>
      ))}
    </div>
  );
}

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading page" className="space-y-6">
      <div className="skeleton h-7 w-64" />
      <div className="panel space-y-4 p-6">
        <div className="skeleton h-4 w-3/4" />
        <div className="skeleton h-4 w-1/2" />
        <div className="skeleton h-40 w-full" />
      </div>
    </div>
  );
}

/** For a page or list that did not load. Always offers another try. */
export function LoadFailed({ what, onRetry }: { what: string; onRetry: () => void }) {
  return (
    <div role="alert" className="panel p-6 text-sm">
      <p className="font-semibold">{what} could not be loaded.</p>
      <p className="mt-1 text-slate-600">Check your connection and try again.</p>
      <button type="button" className="btn mt-4" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

export interface ToastState {
  id: number;
  text: string;
  undo?: () => void;
}

export function Toast({ toast, onClose }: { toast: ToastState | null; onClose: () => void }) {
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => closeRef.current(), toast.undo ? 8000 : 5000);
    return () => clearTimeout(timer);
  }, [toast]);
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-6 z-[1100] flex justify-center">
      {toast && (
        <div
          key={toast.id}
          className="page-in pointer-events-auto flex max-w-xl items-center gap-4 rounded-lg bg-brand-950 px-4 py-3 text-sm text-white shadow-lg"
        >
          <span>{toast.text}</span>
          {toast.undo && (
            <button
              type="button"
              className="min-h-8 px-2 font-semibold underline underline-offset-4"
              onClick={() => {
                toast.undo?.();
                onClose();
              }}
            >
              Undo
            </button>
          )}
          <button type="button" className="min-h-8 px-2 text-brand-200" onClick={onClose}>
            Close
          </button>
        </div>
      )}
    </div>
  );
}

const SHORTCUTS: Array<[string, string]> = [
  ["/", "Search complaints"],
  ["J", "Next complaint in the list"],
  ["K", "Previous complaint in the list"],
  ["Enter", "Open the selected complaint"],
  ["A", "Assign the open complaint"],
  ["Esc", "Back to the list"],
  ["?", "Show this list"],
];

export function ShortcutHelp({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) ref.current?.showModal();
    else ref.current?.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="shortcut-title"
      className="m-auto w-[min(26rem,calc(100%-2rem))] rounded-xl p-6 backdrop:bg-brand-950/50"
    >
      <h2 id="shortcut-title" className="section-title">
        Keyboard shortcuts
      </h2>
      <dl className="mt-4 space-y-3 text-sm">
        {SHORTCUTS.map(([key, what]) => (
          <div key={key} className="flex items-center justify-between gap-4">
            <dt>{what}</dt>
            <dd>
              <kbd>{key}</kbd>
            </dd>
          </div>
        ))}
      </dl>
      <button type="button" className="btn mt-6 w-full" onClick={onClose}>
        Close
      </button>
    </dialog>
  );
}
