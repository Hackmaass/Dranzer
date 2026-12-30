import { Check, Lock, TriangleAlert } from "lucide-react";
import { useEffect, useRef, ViewTransition, type CSSProperties, type ReactNode } from "react";
import type { Category, Department, Grievance } from "../lib/api";
import { kindOf } from "../lib/kinds";
import { AI_LABEL, formatStatusBadge, formatTimeLeft, isAutoRouted, isDone, isLate, JOURNEY, journeyStep, maybeNoComplaint, moodOf, whyShort } from "../lib/plainEnglish";

const FIELD_WORDS = { given: "Given to", started: "At work:", done: "Says it is done:" };

/** The promise as a kilometre stone: how far it still is, or how long it is late. */
export function Stone({ ticket, big = false }: { ticket: Grievance; big?: boolean }) {
  const time = formatTimeLeft(ticket);
  return (
    <span className={`stone ${big ? "stone--big" : ""}`} data-state={time.state}>
      {time.big ? <b>{time.big}</b> : <Check className={big ? "size-9" : "size-5"} strokeWidth={3} aria-hidden="true" />}
      {big && <small>{time.unit}</small>}
    </span>
  );
}

/** What kind of work it is, as a picture. The words always stand beside it. */
export function KindIcon({ department, category, className = "" }: { department?: string; category?: string; className?: string }) {
  const Icon = kindOf(department, category);
  return <Icon className={`kind ${className}`} strokeWidth={2} aria-hidden="true" />;
}

const DAY = 86_400_000;
const CAPS = { ok: "var(--color-slate-800)", near: "var(--color-amber-400)", late: "var(--color-rose-600)", done: "" };
const ON_ROAD = 6;

/** Every open case stands on the road at the day when its promise ends. A pile of stones is a day that needs people. */
export function Road({
  cases,
  nameOf,
  onOpen,
  onMore,
}: {
  cases: Grievance[];
  nameOf: (g: Grievance) => string;
  onOpen: (g: Grievance) => void;
  onMore: () => void;
}) {
  const midnight = new Date().setHours(0, 0, 0, 0);
  const days = Array.from({ length: 9 }, () => [] as Grievance[]); // late, today and the next six days, later
  for (const g of cases) {
    const due = new Date(g.due_at).getTime();
    days[due < Date.now() ? 0 : Math.min(8, 1 + Math.max(0, Math.floor((due - midnight) / DAY)))].push(g);
  }
  const label = (i: number) =>
    i === 0 ? "Late" : i === 1 ? "Today" : i === 8 ? "Later" : new Date(midnight + (i - 1) * DAY + DAY / 2).toLocaleDateString("en-IN", { weekday: "short" });
  return (
    <section aria-labelledby="road-title">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="road-title" className="section-title">
          Deadlines, day by day
        </h2>
        <p className="text-sm text-slate-600">{cases.length} open, each stone is one complaint</p>
      </header>
      <ol className="mt-4 grid grid-cols-9">
        {days.map((day, i) => {
          const late = i === 0 && day.length > 0;
          return (
            <li key={i} className="flex min-w-0 flex-col justify-end">
              <div className="road-day">
                {day.slice(0, day.length > ON_ROAD ? ON_ROAD - 1 : ON_ROAD).map((g) => {
                  const time = formatTimeLeft(g);
                  const text = `${nameOf(g)}, ${g.broad_location_locality}: ${time.text}`;
                  return (
                    <button key={g.grievance_id} type="button" className="road-stone" style={{ "--cap": CAPS[time.state] } as CSSProperties} aria-label={text} onClick={() => onOpen(g)}>
                      <span className={`tip ${i < 3 ? "left-0" : i > 5 ? "right-0" : ""}`} aria-hidden="true">
                        {text}
                      </span>
                    </button>
                  );
                })}
                {day.length > ON_ROAD && (
                  <button type="button" className="h-7 min-w-6 text-xs font-semibold underline underline-offset-2" aria-label={`+${day.length - ON_ROAD + 1} more`} onClick={onMore}>
                    +{day.length - ON_ROAD + 1}
                  </button>
                )}
              </div>
              <div className="road-way" aria-hidden="true" />
              <p className="mt-2 text-center text-xs text-slate-600">
                <span className={i === 1 ? "font-bold text-slate-900 sm:rounded-sm sm:bg-slate-800 sm:px-1.5 sm:py-0.5 sm:text-white" : ""}>{label(i)}</span>
                <span className={`mt-0.5 block text-lg font-bold tabular-nums ${late ? "text-rose-700" : day.length ? "text-slate-900" : "font-normal text-slate-500"}`}>{day.length}</span>
              </p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** The four steps of every case. */
export function Journey({ status }: { status: string }) {
  const at = journeyStep(status);
  return (
    <ol className="grid grid-cols-4 gap-1.5" aria-label="How far the case is">
      {JOURNEY.map((name, i) => (
        <li key={name} aria-current={i === at ? "step" : undefined} className="min-w-0 text-xs">
          <span className={`block h-1.5 ${i > at ? "bg-slate-200" : i === 3 ? "bg-emerald-600" : "bg-brand-600"}`} />
          <span className={`mt-1 block ${i === at ? "font-bold" : "text-slate-600"}`}>{name}</span>
        </li>
      ))}
    </ol>
  );
}

/** Why the case stands where it stands, in one sentence. */
function standing(g: Grievance): string {
  if (isDone(g)) return formatStatusBadge(g.status).label;
  if (g.field) return `${FIELD_WORDS[g.field.state]} ${g.field.name}`;
  if (g.status !== "In Progress") return whyShort(g);
  return isAutoRouted(g) ? "Sent automatically" : "Work started";
}

const COLUMNS = "@xl:grid-cols-[5.25rem_minmax(0,1fr)_11.5rem] @4xl:grid-cols-[6rem_minmax(0,1fr)_14rem_11rem]";

/** The names of the columns, said once, so that no row has to repeat them. */
export function CaseColumns() {
  return (
    <div className={`${COLUMNS} hidden gap-x-5 border-b border-slate-200 px-4 py-2 text-xs text-slate-600 @xl:grid`}>
      <span>Time</span>
      <span>Complaint</span>
      <span>Why it is here</span>
      <span className="hidden @4xl:block">{AI_LABEL}</span>
    </div>
  );
}

/** The shared row for every list of cases. "slim" is the list beside an open case. */
export function CaseRow({
  ticket,
  category,
  department,
  slim = false,
  current = false,
  onOpen,
  onPoint,
}: {
  ticket: Grievance;
  category?: Category;
  department?: Department;
  slim?: boolean;
  current?: boolean;
  onOpen: () => void;
  /** The mouse or the keyboard is on the row, or has left it. */
  onPoint?: (on: boolean) => void;
}) {
  const time = formatTimeLeft(ticket);
  const similar = ticket.linked_reports ?? 0;
  const hidden = ticket.identity_hiding || ticket.sensitive;
  const name = category?.subcategory || ticket.category_id;
  const critical = time.open && ticket.priority === "CRITICAL" && (
    <span className="tag gap-1 bg-rose-50 font-semibold text-rose-700">
      <TriangleAlert className="size-3.5" aria-hidden="true" />
      Critical
    </span>
  );
  const place = `${ticket.broad_location_locality}, ${ticket.broad_location_taluka}`;

  if (slim)
    return (
      <button type="button" data-case-row aria-current={current || undefined} onClick={onOpen} className="case-row case-row--slim">
        <Stone ticket={ticket} />
        <span className="min-w-0 text-sm leading-5">
          <span className="flex items-baseline justify-between gap-3">
            <span className="truncate font-bold">{name}</span>
            <span className={`shrink-0 text-xs font-semibold ${time.className}`}>{time.text}</span>
          </span>
          <span className="block truncate text-slate-600">{place}</span>
          <span className="mt-0.5 flex items-center gap-2">
            {critical}
            {hidden && <Lock className="size-3.5 shrink-0" aria-label="Private" />}
            <span className="truncate font-medium text-slate-700">{standing(ticket)}</span>
          </span>
        </span>
      </button>
    );

  return (
    <ViewTransition default="none" enter="row-new" exit="row-old" update="row-moves">
    <button
      type="button"
      data-case-row
      onClick={onOpen}
      onPointerEnter={onPoint && (() => onPoint(true))}
      onPointerLeave={onPoint && (() => onPoint(false))}
      onFocus={onPoint && (() => onPoint(true))}
      onBlur={onPoint && (() => onPoint(false))}
      className={`case-row ${COLUMNS}`}
    >
      <span className={`when row-span-2 self-start @xl:row-span-1 @xl:self-center ${time.className}`}>
        <ViewTransition name={`stone-${ticket.grievance_id}`} default="none" share="stone-grows">
          <Stone ticket={ticket} />
        </ViewTransition>
        <span className="w-9 @max-xl:hidden">{time.unit}</span>
      </span>
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5">
          <KindIcon department={ticket.department_id} category={ticket.category_id} />
          <span className="max-w-[calc(100%-2.25rem)] font-bold leading-6 text-slate-900 max-sm:w-[calc(100%-2.25rem)]">{name}</span>
          {critical}
          {maybeNoComplaint(ticket) && <span className="tag bg-amber-50 text-amber-700">Not a complaint?</span>}
          <span className="text-sm leading-5 text-slate-600">{place}</span>
          {time.big && <span className={`text-sm font-semibold leading-5 @xl:hidden ${time.className}`}>{time.text}</span>}
        </span>
        {hidden ? (
          <span className="mt-0.5 flex items-center gap-1.5 text-sm leading-5 text-slate-600">
            <Lock className="size-3.5 shrink-0" aria-hidden="true" />
            {ticket.sensitive ? "Private. Read it on its own page." : "Anonymous"}
          </span>
        ) : (
          <span className="mt-0.5 line-clamp-1 max-w-[80ch] text-sm leading-5 text-slate-700">“{ticket.english_complaint_text}”</span>
        )}
      </span>
      <span className="block min-w-0 text-sm leading-5 text-slate-900 @max-xl:flex @max-xl:flex-wrap @max-xl:gap-x-2">
        <span className="font-semibold">{standing(ticket)}</span>
        {/* A near or missed day is already on the stone; a warning ahead of time is not. */}
        {isLate(ticket) && time.state === "ok" && <strong className="font-semibold text-amber-700 @xl:block">May run late</strong>}
        <span className="block truncate text-slate-600">{department?.department_name || ticket.department_id}</span>
        {(similar > 0 || ticket.duplicate_group_id) && (
          <span className="block text-slate-600">{similar > 0 ? `${similar} similar ${similar === 1 ? "report" : "reports"}` : "Similar reports"}</span>
        )}
      </span>
      <span className="hidden text-sm leading-5 text-slate-600 @4xl:block">
        {!ticket.ai_auto_closed && <span className="block">{Math.round(ticket.confidence_score * 100)}% sure of the type</span>}
        Mood: {moodOf(ticket)}
      </span>
    </button>
    </ViewTransition>
  );
}

export function priorityLabel(priority: string): string {
  return `${priority.charAt(0)}${priority.slice(1).toLowerCase()} priority`;
}

/** The shape of a CaseRow, so little moves when the real rows arrive. */
export function CaseRowsSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading complaints" className="divide-y divide-slate-200">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-5 px-4 py-2.5">
          <div className="skeleton h-12.5 w-9.5 rounded-t-full" />
          <div className="min-w-0 flex-1 space-y-3">
            <div className="skeleton h-4 w-56 max-w-full" />
            <div className="skeleton h-3 w-96 max-w-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** `inside`: the page has its head already. */
export function PageSkeleton({ inside = false }: { inside?: boolean }) {
  return (
    <div role="status" aria-label="Loading page" className="space-y-6">
      {!inside && (
        <div className="room">
          <div className="skeleton h-9 w-64" />
        </div>
      )}
      <div className="space-y-4 py-2">
        <div className="skeleton h-4 w-3/4" />
        <div className="skeleton h-4 w-1/2" />
        <div className="skeleton h-40 w-full" />
      </div>
    </div>
  );
}

/** For a page or list that did not load. Always offers another try. */
/** Give the page's title when nothing else of the page is there. */
export function LoadFailed({ what, onRetry, title }: { what: string; onRetry: () => void; title?: string }) {
  return (
    <>
      {title && (
        <header className="room mb-6">
          <h1 className="page-title">{title}</h1>
        </header>
      )}
      <div role="alert" className="panel p-6 text-sm">
        <p className="font-semibold">{what} could not be loaded.</p>
        <p className="mt-1 text-slate-600">Check your connection and try again.</p>
        <button type="button" className="btn mt-4" onClick={onRetry}>
          Try again
        </button>
      </div>
    </>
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
    <div aria-live="polite" className="pointer-events-none notice fixed inset-x-4 bottom-20 z-[1100] lg:bottom-6 flex justify-center">
      {toast && (
        <div
          key={toast.id}
          className="page-in pointer-events-auto flex max-w-xl items-center gap-4 rounded-lg bg-slate-900 py-2.5 pl-5 pr-3 text-sm text-white shadow-(--shadow-float)"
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
      className="m-auto w-[min(26rem,calc(100%-2rem))] rounded-xl p-6 backdrop:bg-brand-950/60"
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

/** A part of a sheet that is folded until somebody needs it. `open`: it has something to decide. */
export function Disclosure({ id, title, note, open, children }: { id?: string; open?: boolean; title: string; note?: string; children: ReactNode }) {
  return (
    <details id={id} className="disclosure" open={open}>
      <summary>
        <span>
          {title}
          {note && <span className="ml-2 text-sm font-normal text-slate-600">{note}</span>}
        </span>
      </summary>
      <div className="px-5 pb-6 text-sm sm:px-6">{children}</div>
    </details>
  );
}

/** A part of a page under its own heading. Nothing is folded away. */
export function Part({ id, title, note, children }: { id?: string; title: string; note?: string; children: ReactNode }) {
  return (
    <section id={id} className="case-part" aria-label={title}>
      <h2 className="section-title">
        {title}
        {note && <span className="ml-3 text-sm font-normal tracking-normal text-slate-600">{note}</span>}
      </h2>
      <div className="mt-3 text-sm">{children}</div>
    </section>
  );
}
