import { useEffect, useMemo, useState } from "react";
import { DepartmentNumbers } from "../components/DepartmentPicker";
import { NextUp } from "../components/NextUp";
import { useWide } from "../lib/wide";
import { CaseRow, CaseRowsSkeleton } from "../components/ui";
import { Deadlines, Strip } from "../components/Charts";
import { api, type Category, type Department, type FieldWorker, type Grievance, type Officer, type Role } from "../lib/api";
import { isDone, isLate, isOverdue, maybeNoComplaint, needsOfficerDecision } from "../lib/plainEnglish";

interface DeskPageProps {
  token: string;
  officer: Officer;
  queue: Grievance[];
  loading: boolean;
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onOpenFilteredQueue: (filter: { dept?: string; search?: string; view?: string }) => void;
  /** A supervisor looks at this one department. */
  department?: Department;
  onDelays?: () => void;
}

interface Pile {
  title: string;
  help: string;
  test: (g: Grievance) => boolean;
  /** Without one the pile waits for this officer. */
  state?: "late" | "soon" | "working";
}

const has = (g: Grievance, ...rules: string[]) => rules.some((rule) => g.policy_gate_reason.includes(rule));
const LATE: Pile = { state: "late", title: "Late", help: "The promised day has passed. Ask what is holding the work up.", test: isOverdue };
const SOON: Pile = { state: "soon", title: "May run late", help: "There is still time. Look at these before their day comes.", test: isLate };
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
    SOON,
    { title: "Other complaints that wait", help: "Check them and start the work.", test: (g) => needsOfficerDecision(g) && g.status !== "In Progress" },
  ],
  tahsildar: [
    LATE,
    SOON,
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
    SOON,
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
  department,
  onDelays,
}: DeskPageProps) {
  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);
  const deptMap = useMemo(() => new Map(departments.map((d) => [d.department_id, d])), [departments]);
  const open = useMemo(() => queue.filter((g) => !isDone(g)), [queue]);
  const piles = useMemo(() => {
    const own = PILES[department ? "department_officer" : officer.role] ?? [];
    const all = own.map((pile) => ({ ...pile, title: department ? pile.title.replace("for your", "for this").replace("Your field", "The field") : pile.title, cases: [] as Grievance[] }));
    for (const g of open) all.find((pile) => pile.test(g))?.cases.push(g);
    return all.filter((pile) => pile.cases.length > 0);
  }, [open, officer.role, department]);

  const waiting = open.filter(needsOfficerDecision).length;
  const late = open.filter(isOverdue).length;
  const place = department?.department_name || officer.department_name || (officer.taluka && `${officer.taluka} taluka`) || "Sorting desk";
  const wide = useWide();
  const isDepartment = !!department || officer.role === "department_officer";
  const departmentId = department?.department_id ?? officer.department_id;

  const sideLists = () => (
    <>
      {department && (
        <DepartmentNumbers token={token} department={department} queue={queue} onDelays={() => onDelays?.()} onDone={() => onOpenFilteredQueue({ view: "done" })} />
      )}
      {isDepartment && departmentId && <FieldTeam token={token} departmentId={departmentId} version={queue} title={department && "Field workers"} />}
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
  const mine = piles.flatMap((pile) => pile.cases).filter(needsOfficerDecision);

  return (
    <div className="board">
      <header>
        <h1 className="board-title">{place}</h1>
        <p className="mt-1 min-h-6 text-base text-slate-600">
          {!loading && (
            <>
              {open.length} open {open.length === 1 ? "complaint" : "complaints"}
              {waiting > 0 && `, ${waiting} waiting for an officer`}
              {late > 0 && <strong className="font-bold text-rose-700">, {late} late</strong>}
            </>
          )}
        </p>
      </header>

      {/* The piles of the desk. A press goes to the pile. */}
      <Strip
        label="Your piles"
        parts={piles.map((pile, i) => ({
          key: pile.title,
          tone: pile.state ?? (i === 0 ? "waiting" : "plain"),
          label: pile.title,
          value: pile.cases.length,
          foot: pile.help,
          onOpen: () => document.getElementById(`pile-${i}`)?.scrollIntoView({ block: "start" }),
        }))}
      />

      <div className="board-row board-row--desk" data-mine={loading || mine.length > 0 || undefined}>
        <div className="space-y-4">
          {/* What comes after it stands in the piles beside it. */}
          {(loading || mine.length > 0) && <NextUp
            alone
            cases={mine}
            loading={loading}
            empty="New complaints appear here on their own, most urgent first."
            categories={catMap}
            departments={deptMap}
            onOpen={onSelectTicket}
            onAll={() => onOpenFilteredQueue({})}
          />}
          {wide && sideLists()}
        </div>

        <div className="@container min-w-0 space-y-4">
          {loading ? (
            <div className="panel"><CaseRowsSkeleton rows={5} /></div>
          ) : piles.length === 0 ? (
            <p className="panel board-part text-slate-600">Nothing is open. New complaints appear here on their own.</p>
          ) : (
            piles.map((pile, i) => (
              <section key={pile.title} id={`pile-${i}`} className="panel scroll-mt-24 pb-2" aria-label={pile.title}>
                <div className="flex flex-wrap items-baseline gap-x-3 px-5 pb-2 pt-4">
                  <h2 className="section-title">{pile.title}</h2>
                  <p className="text-sm text-slate-600">{pile.help}</p>
                </div>
                <div className="divide-y divide-slate-200 border-t border-slate-200">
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
                  <button type="button" className="btn btn-quiet ml-3 mt-1" onClick={() => onOpenFilteredQueue({})}>
                    {pile.cases.length - 5} more in the list
                  </button>
                )}
              </section>
            ))
          )}
          {open.length > 0 && (
            <Deadlines
              cases={open}
              nameOf={(g) => catMap.get(g.category_id)?.subcategory || g.category_id}
              onOpen={onSelectTicket}
              onMore={() => onOpenFilteredQueue({})}
            />
          )}
        </div>
      </div>

      {!wide && sideLists()}
    </div>
  );
}

function count(cases: Grievance[], key: (g: Grievance) => string): Array<[string, number]> {
  const found = new Map<string, number>();
  for (const g of cases) found.set(key(g), (found.get(key(g)) ?? 0) + 1);
  return [...found].sort((a, b) => b[1] - a[1]).slice(0, 6);
}

function Counts({ title, rows }: { title: string; rows: Array<[string, number, () => void]> }) {
  return (
    <section className="panel board-part">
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

function FieldTeam({ token, departmentId, version, title = "Your field workers" }: { token: string; departmentId: string; version: unknown; title?: string }) {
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
    <section className="panel board-part">
      <h2 className="text-base font-bold">{title}</h2>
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
