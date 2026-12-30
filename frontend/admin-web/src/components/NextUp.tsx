import { Lock } from "lucide-react";
import type { Category, Department, Grievance } from "../lib/api";
import { formatTimeLeft, whyHeld, whyShort } from "../lib/plainEnglish";
import { priorityLabel, Stone } from "./ui";

/** The one complaint to open now, with enough of it to begin, and the ones after it. The same green as the decision beside a case. */
export function NextUp({
  cases,
  loading,
  empty,
  categories,
  departments,
  onOpen,
  onPoint,
  onAll,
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
}) {
  const [first, ...rest] = cases;
  const nameOf = (g: Grievance) => categories.get(g.category_id)?.subcategory || g.category_id;
  const point = (g: Grievance) =>
    onPoint && { onPointerEnter: () => onPoint(g), onPointerLeave: () => onPoint(null), onFocus: () => onPoint(g), onBlur: () => onPoint(null) };
  if (loading) return <section className="act on-plate next-up" role="status" aria-label="Loading complaints" />;
  if (!first)
    return (
      <section className="act on-plate next-up" aria-label="Next complaint">
        <h2 className="act-says">Nothing waits here</h2>
        <p className="mt-2 text-sm text-[#d5e8dd]">{empty}</p>
      </section>
    );
  const hidden = first.sensitive || first.identity_hiding;
  const time = formatTimeLeft(first);
  return (
    <section className="act on-plate next-up" aria-label="Next complaint">
      <div {...point(first)}>
        <div className="flex items-center gap-4">
          <Stone ticket={first} big />
          <div className="min-w-0">
            {time.open && first.priority === "CRITICAL" && <span className="tag mb-1 bg-white text-rose-700">{priorityLabel(first.priority)}</span>}
            <h2 className="act-says">{nameOf(first)}</h2>
            <p className="text-sm text-[#d5e8dd]">{first.broad_location_locality}, {first.broad_location_taluka}</p>
          </div>
        </div>
        {hidden ? (
          <p className="mt-4 flex items-center gap-2 text-base">
            <Lock className="size-4 shrink-0" aria-hidden="true" />
            Private. Open it when nobody else can see your screen.
          </p>
        ) : (
          <p className="mt-4 line-clamp-3 text-lg leading-7">“{first.english_complaint_text}”</p>
        )}
        <p className="mt-3 text-sm text-[#d5e8dd]">
          {whyHeld(first)} {departments.get(first.department_id)?.department_name}.
        </p>
        <button type="button" className="btn btn-act mt-4 min-h-12 w-full text-base" onClick={() => onOpen(first)}>
          Open and decide
        </button>
      </div>
      {rest.length > 0 && (
        <>
          <h3 className="mt-7 text-base font-bold">After this one</h3>
          <ul className="mt-1.5">
            {rest.slice(0, 4).map((g) => (
              <li key={g.grievance_id}>
                <button type="button" data-case-row className="next-row" onClick={() => onOpen(g)} {...point(g)}>
                  <Stone ticket={g} />
                  <span className="min-w-0 leading-5">
                    <span className="block truncate font-semibold">{nameOf(g)}</span>
                    <span className="block truncate text-[#d5e8dd]">{g.broad_location_locality}, {g.broad_location_taluka}</span>
                    <span className="sr-only">{formatTimeLeft(g).text}. </span>
                    <span className="block truncate text-[#d5e8dd]">{whyShort(g)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className="mt-2 min-h-11 text-sm font-semibold underline underline-offset-4" onClick={onAll}>
            See all {cases.length} that wait
          </button>
        </>
      )}
    </section>
  );
}
