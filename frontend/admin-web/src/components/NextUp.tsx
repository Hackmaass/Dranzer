import { Lock, TriangleAlert } from "lucide-react";
import type { Category, Department, Grievance } from "../lib/api";
import { formatTimeLeft, whyHeld, whyShort } from "../lib/plainEnglish";
import { priorityLabel, Stone } from "./ui";

/** The one complaint to open now, with enough of it to begin, and the ones after it. The one large piece of gold on the page: your turn. */
export function NextUp({
  cases,
  loading,
  empty,
  categories,
  departments,
  onOpen,
  onPoint,
  onAll,
  alone = false,
}: {
  cases: Grievance[];
  loading: boolean;
  /** What to say when nothing waits. */
  empty: string;
  categories: Map<string, Category>;
  departments: Map<string, Department>;
  onOpen: (ticket: Grievance) => void;
  /** The mouse or the keyboard is on a complaint, or has left it. */
  onPoint?: (ticket: Grievance | null) => void;
  onAll: () => void;
  /** The others stand beside it already. */
  alone?: boolean;
}) {
  const [first, ...rest] = cases;
  const nameOf = (g: Grievance) => categories.get(g.category_id)?.subcategory || g.category_id;
  const point = (g: Grievance) =>
    onPoint && { onPointerEnter: () => onPoint(g), onPointerLeave: () => onPoint(null), onFocus: () => onPoint(g), onBlur: () => onPoint(null) };
  if (loading) return <section className="next-up" role="status" aria-label="Loading complaints" />;
  if (!first)
    return (
      <section className="next-up next-up--none" aria-label="Next complaint">
        <h2 className="section-title">Nothing waits here</h2>
        <p className="mt-1 text-slate-600">{empty}</p>
      </section>
    );
  const hidden = first.sensitive || first.identity_hiding;
  const time = formatTimeLeft(first);
  return (
    <section className="next-up" aria-label="Next complaint">
      <div className="next-first" {...point(first)}>
        <div className="flex items-start gap-5">
          <Stone ticket={first} big />
          <div className="min-w-0">
            <h2 className="tall next-name">{nameOf(first)}</h2>
            <p className="mt-1 font-medium">{first.broad_location_locality}, {first.broad_location_taluka}</p>
            {time.open && first.priority === "CRITICAL" && <span className="tag mt-2 gap-1 bg-rose-600 text-white"><TriangleAlert className="size-3.5" aria-hidden="true" />{priorityLabel(first.priority)}</span>}
          </div>
        </div>
        {hidden ? (
          <p className="next-said flex gap-3">
            <Lock className="mt-1.5 size-5 shrink-0" aria-hidden="true" />
            Private. Open it when nobody else can see your screen.
          </p>
        ) : (
          <p className="next-said line-clamp-4">“{first.english_complaint_text}”</p>
        )}
        <p className="pb-6 font-medium">
          {whyHeld(first)} {departments.get(first.department_id)?.department_name}.
        </p>
        <button type="button" className="btn btn-primary min-h-14 text-lg" onClick={() => onOpen(first)}>
          Open and decide
        </button>
      </div>
      {rest.length > 0 && !alone && (
        <div className="next-rest">
          <h3 className="flex items-baseline justify-between gap-4 text-base font-bold">
            After this one
            <button type="button" className="min-h-10 text-sm font-semibold underline underline-offset-4" onClick={onAll}>
              See all {cases.length} that wait
            </button>
          </h3>
          <ul>
            {rest.slice(0, 3).map((g) => (
              <li key={g.grievance_id}>
                <button type="button" data-case-row className="next-row" onClick={() => onOpen(g)} {...point(g)}>
                  <Stone ticket={g} />
                  <span className="min-w-0 leading-5">
                    <span className="block truncate font-bold">{nameOf(g)}</span>
                    <span className="block truncate">{g.broad_location_locality}, {g.broad_location_taluka}</span>
                    <span className="sr-only">{formatTimeLeft(g).text}. </span>
                    <span className="block truncate">{whyShort(g)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
