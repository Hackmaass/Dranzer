import { useEffect, useMemo, useState } from "react";
import { NextUp } from "../components/NextUp";
import { useWide } from "../lib/wide";
import { CaseRow, CaseRowsSkeleton, Road } from "../components/ui";
import { api, type Category, type Department, type FieldWorker, type Grievance, type Officer, type Role } from "../lib/api";
import { isDone, isLate, maybeNoComplaint, needsOfficerDecision } from "../lib/plainEnglish";

interface DeskPageProps {
  token: string;
  officer: Officer;
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onOpenFilteredQueue: (filter: { dept?: string; search?: string }) => void;
}

interface Pile {
  title: string;
  help: string;
  test: (g: Grievance) => boolean;
  /** Without one the pile waits for this officer. */
  state?: "late" | "working";
}

const has = (g: Grievance, ...rules: string[]) => rules.some((rule) => g.policy_gate_reason.includes(rule));
const LATE: Pile = { state: "late", title: "Late, or soon late", help: "Ask what is holding the work up.", test: isLate };
const AT_WORK: Pile = { state: "working", title: "Work is going on", help: "Nothing to do now.", test: (g) => g.status === "In Progress" };

/** Every open case lies on the first pile that fits. */
const PILES: Partial<Record<Role, Pile[]>> = {
  grievance_officer: [
    {
      title: "Look at these first",
      help: "Somebody may be in danger.",
      test: (g) =>
        needsOfficerDecision(g) && (g.priority === "CRITICAL" || has(g, "URGENT_REVIEW", "SAFETY_SCREEN_HOLD")),
    },
    { title: "Reopened by the citizen", help: "The problem is not fixed yet.", test: (g) => g.status === "Disputed" },
    {
      title: "Private complaints",
      help: "Read each one yourself and decide who helps.",
      test: (g) => needsOfficerDecision(g) && (g.sensitive || has(g, "INTEGRITY_HOLD")),
    },
    {
      title: "The AI was not sure",
      help: "Check the type and the department. Only you can close a message that is not a complaint.",
      test: (g) => needsOfficerDecision(g) && (has(g, "LOW_CONFIDENCE_HOLD") || maybeNoComplaint(g)),
    },
    {
      title: "Maybe the same problem twice",
      help: "Compare the reports, then decide.",
      test: (g) => needsOfficerDecision(g) && has(g, "DUPLICATE_CLUSTER_ALERT"),
    },
    LATE,
    { title: "Other complaints that wait", help: "Check them and start the work.", test: (g) => needsOfficerDecision(g) && g.status !== "In Progress" },
  ],
  tahsildar: [
    LATE,
    { title: "Nobody has started yet", help: "You can start the work or send somebody.", test: needsOfficerDecision },
    AT_WORK,
  ],
  department_officer: [
    {
      title: "Your field worker says it is done",
      help: "Check the note and the photo, then mark it as fixed.",
      test: (g) => g.field?.state === "done",
    },
    LATE,
    { title: "New for your department", help: "Start the work, or give it to a field worker.", test: needsOfficerDecision },
    AT_WORK,
  ],
};

/** The first page of everybody between the head of the district and the field worker. */
export function DeskPage({
  token,
  officer,
  queue,
  loading,
  categories,
  departments,
  onSelectTicket,
  onOpenFilteredQueue,
}: DeskPageProps) {
  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);
  const open = useMemo(() => queue.filter((g) => !isDone(g)), [queue]);
  const piles = useMemo(() => {
    const all = (PILES[officer.role] ?? []).map((pile) => ({ ...pile, cases: [] as Grievance[] }));
    for (const g of open) all.find((pile) => pile.test(g))?.cases.push(g);
    return all.filter((pile) => pile.cases.length > 0);
  }, [open, officer.role]);

  const waiting = open.filter(needsOfficerDecision).length;
  const late = open.filter(isLate).length;
  const place = officer.department_name || (officer.taluka && `${officer.taluka} taluka`) || "Sorting desk";
  const wide = useWide();
  const isDepartment = officer.role === "department_officer";

  const sideLists = () => (
    <>
      {isDepartment && officer.department_id && <FieldTeam token={token} departmentId={officer.department_id} version={queue} />}
      {!isDepartment && (
        <Counts
          title="Open cases by department"
          rows={count(open, (g) => g.department_id).map(([id, n]) => [deptMap.get(id)?.department_name ?? id, n, () => onOpenFilteredQueue({ dept: id })])}
        />
      )}
      <Counts
        title={officer.taluka ? "Open cases by place" : "Open cases by taluka"}
        rows={count(open, (g) => (officer.taluka ? g.broad_location_locality : g.broad_location_taluka)).map(([name, n]) => [
          name,
          n,
          () => onOpenFilteredQueue({ search: name }),
        ])}
      />
    </>
  );
  const mine = piles.filter((pile) => !pile.state).flatMap((pile) => pile.cases);

  return (
    <>
      <div className="desk">
        <div className="desk-side">
          <h1 className="text-[2rem] font-bold leading-[1.15] tracking-[-0.03em]">{place}</h1>
          <p className="mt-2 min-h-6 text-base">
            {!loading && (
              <>
                {open.length} open {open.length === 1 ? "complaint" : "complaints"}
                {waiting > 0 && `, ${waiting} waiting for an officer`}
                {late > 0 && <strong className="font-bold text-rose-700">, {late} late or soon late</strong>}
              </>
            )}
          </p>
          {/* The piles of the desk. A press goes to the pile. */}
          <ul className="mt-5">
            {piles.map((pile, i) => (
              <li key={pile.title}>
                <button type="button" className="tally" onClick={() => document.getElementById(`pile-${i}`)?.scrollIntoView({ block: "start" })}>
                  <span className="tally-paint" data-paint={pile.state ?? "waiting"} aria-hidden="true" />
                  <span>{pile.title}</span>
                  <b>{pile.cases.length}</b>
                </button>
              </li>
            ))}
          </ul>
          {wide && <div className="mt-9 space-y-8">{sideLists()}</div>}
        </div>

        <div className="desk-piles">
          {loading ? (
            <CaseRowsSkeleton rows={5} />
          ) : piles.length === 0 ? (
            <p className="p-8 text-slate-600">Nothing is open. New complaints appear here on their own.</p>
          ) : (
            piles.map((pile, i) => (
              <section key={pile.title} id={`pile-${i}`} className="scroll-mt-16 pb-6" aria-label={pile.title}>
                <div className="flex flex-wrap items-baseline gap-x-3 border-b-2 border-slate-900 px-4 pb-2 pt-5">
                  <h2 className="section-title">{pile.title}</h2>
                  <p className="text-sm text-slate-600">{pile.help}</p>
                </div>
                <div className="divide-y divide-slate-200">
                  {pile.cases.slice(0, 5).map((g) => (
                    <CaseRow
                      key={g.grievance_id}
                      ticket={g}
                      category={catMap.get(g.category_id)}
                      department={deptMap.get(g.department_id)}
                      onOpen={() => onSelectTicket(g)}
                    />
                  ))}
                </div>
                {pile.cases.length > 5 && (
                  <button type="button" className="btn btn-quiet ml-2 mt-1" onClick={() => onOpenFilteredQueue({})}>
                    {pile.cases.length - 5} more in the list
                  </button>
                )}
              </section>
            ))
          )}
        </div>

        <NextUp
          cases={mine}
          loading={loading}
          empty="New complaints appear here on their own, most urgent first."
          categories={catMap}
          departments={deptMap}
          onOpen={onSelectTicket}
          onAll={() => onOpenFilteredQueue({})}
        />
      </div>

      <div className="sheet space-y-12 py-12">
        {open.length > 0 && (
          <Road
            cases={open}
            nameOf={(g) => catMap.get(g.category_id)?.subcategory || g.category_id}
            onOpen={onSelectTicket}
            onMore={() => onOpenFilteredQueue({})}
          />
        )}
        {!wide && <div className="space-y-8">{sideLists()}</div>}
      </div>
    </>
  );
}

function count(cases: Grievance[], key: (g: Grievance) => string): Array<[string, number]> {
  const found = new Map<string, number>();
  for (const g of cases) found.set(key(g), (found.get(key(g)) ?? 0) + 1);
  return [...found].sort((a, b) => b[1] - a[1]).slice(0, 6);
}

function Counts({ title, rows }: { title: string; rows: Array<[string, number, () => void]> }) {
  return (
    <section>
      <h2 className="text-base font-bold">{title}</h2>
      {rows.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No open cases.</p>
      ) : (
        <ul className="mt-2 divide-y divide-slate-200">
          {rows.map(([name, n, open]) => (
            <li key={name}>
              <button
                type="button"
                className="flex min-h-11 w-full items-center justify-between gap-4 py-2 text-left text-sm hover:underline"
                onClick={open}
              >
                <span>{name}</span>
                <span className="font-semibold tabular-nums">{n}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function FieldTeam({ token, departmentId, version }: { token: string; departmentId: string; version: unknown }) {
  const [team, setTeam] = useState<FieldWorker[] | null>(null);
  useEffect(() => {
    let active = true;
    api
      .getFieldWorkers(token, departmentId)
      .then((people) => active && setTeam(people))
      .catch(() => {}); // The list of cases does not depend on it.
    return () => {
      active = false;
    };
  }, [token, departmentId, version]);
  if (!team) return null;
  return (
    <section>
      <h2 className="text-base font-bold">Your field workers</h2>
      {team.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">There are none yet. The head of the district can make a login for them.</p>
      ) : (
        <ul className="mt-2 divide-y divide-slate-200 text-sm">
          {team.map((person) => (
            <li key={person.officer_id} className="flex min-h-11 items-center justify-between gap-4 py-2">
              <span>{person.full_name}</span>
              <span className="tabular-nums text-slate-600">{person.open_cases} open</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
