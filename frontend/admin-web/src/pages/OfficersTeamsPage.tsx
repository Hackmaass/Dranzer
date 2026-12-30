import { useWide } from "../lib/wide";
import { KindIcon } from "../components/ui";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { api, type Category, type Department, type Grievance } from "../lib/api";
import { buildTeamDirectory, formatStatusBadge } from "../lib/plainEnglish";

interface OfficersTeamsPageProps {
  token: string;
  queue: Grievance[];
  categories: Category[];
  departments: Department[];
  onSelectTicket: (ticket: Grievance) => void;
  onTicketUpdated: (updated: Grievance) => void;
}

export function OfficersTeamsPage({
  token,
  queue,
  categories,
  departments,
  onSelectTicket,
  onTicketUpdated,
}: OfficersTeamsPageProps) {
  const wide = useWide();
  const [shownId, setShownId] = useState("");
  const [search, setSearch] = useState("");
  const [allocatingDeptId, setAllocatingDeptId] = useState<string | null>(null);
  const [selectedTicketId, setSelectedTicketId] = useState<string>("");
  const [selectedOfficerName, setSelectedOfficerName] = useState<string>("");
  const [customOfficerName, setCustomOfficerName] = useState<string>("");
  const [reason, setReason] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const directory = useMemo(
    () => buildTeamDirectory(departments, categories, queue),
    [departments, categories, queue]
  );

  const activeAssignableTickets = useMemo(
    () => queue.filter((g) => g.status !== "Closed"),
    [queue]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    // The busiest first: that is where help is needed.
    const busiest = [...directory].sort((a, b) => b.openTickets.length - a.openTickets.length);
    if (!q) return busiest;
    return busiest.filter(
      (entry) =>
        entry.department.department_name.toLowerCase().includes(q) ||
        entry.department.service_scope.toLowerCase().includes(q) ||
        entry.primaryOfficer.toLowerCase().includes(q) ||
        entry.handledCategories.some((c) => c.subcategory.toLowerCase().includes(q))
    );
  }, [directory, search]);

  const openAllocationForm = (deptId: string, suggested: string[]) => {
    const matchingTicket =
      activeAssignableTickets.find((g) => g.department_id === deptId) ||
      activeAssignableTickets[0];
    setAllocatingDeptId(deptId);
    setSelectedTicketId(matchingTicket?.grievance_id || "");
    setSelectedOfficerName(suggested[0] || "");
    setCustomOfficerName("");
    setReason("");
    setFeedback(null);
  };

  const submitAllocation = async (deptId: string) => {
    const targetOfficer = (customOfficerName.trim() || selectedOfficerName).trim();
    if (!selectedTicketId || !targetOfficer) {
      setFeedback("Pick a ticket and officer role before allocating.");
      return;
    }
    setBusy(true);
    setFeedback(null);
    try {
      const updated = await api.assignGrievance(token, selectedTicketId, {
        department_id: deptId,
        assigned_officer: targetOfficer,
        reason: reason.trim() || "Allocated by Command Centre Supervisor",
      });
      onTicketUpdated(updated);
      setFeedback(`Assigned ${selectedTicketId} to ${targetOfficer} (it is in the decision log).`);
      setAllocatingDeptId(null);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed to allocate task");
    } finally {
      setBusy(false);
    }
  };

  const shown = filtered.find((entry) => entry.department.department_id === shownId) ?? (wide ? filtered[0] : undefined);
  const detail = (entry: (typeof filtered)[number]) => {
    const { department: d, primaryOfficer, suggestedOfficers, handledCategories, openTickets } = entry;
    const isAllocating = allocatingDeptId === d.department_id;
    return (
      <>
        <p className="mb-5 mt-1 text-base text-slate-600">{d.service_scope}</p>
              <div className="space-y-6">
              <div className="space-y-3">
                <div>
                  <div className="font-semibold">{primaryOfficer}</div>
                  <div className="text-slate-600">{d.contact_email_demo}</div>
                </div>

                {handledCategories.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {handledCategories.map((c) => (
                      <span
                        key={c.category_id}
                        className={`tag ${
                          c.sensitive
                            ? "bg-amber-50 text-amber-800 border-amber-300"
                            : "bg-white text-slate-700 border-slate-300"
                        }`}
                      >
                        {c.subcategory}, {c.sla_days} day{c.sla_days === 1 ? "" : "s"}
                      </span>
                    ))}
                  </div>
                )}

                {openTickets.length > 0 && (
                  <div className="border-t border-slate-300 pt-2 space-y-1">
                    <div className="text-xs font-semibold text-slate-700">
                      Open complaints
                    </div>
                    {openTickets.slice(0, 3).map((t) => (
                      <button
                        key={t.grievance_id}
                        type="button"
                        onClick={() => onSelectTicket(t)}
                        className="min-h-11 w-full text-left px-2 py-1.5 rounded bg-white hover:bg-brand-50 flex items-center justify-between gap-2"
                      >
                        <span className="truncate text-slate-800">
                          <span className="whitespace-nowrap font-semibold">{t.grievance_id}</span>{" "}
                          {t.ai_summary}
                        </span>
                        <span
                          className={`tag shrink-0 ${
                            formatStatusBadge(t.status).className
                          }`}
                        >
                          {formatStatusBadge(t.status).label}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Quick Allocate Action */}
              <div className="pt-2 border-t border-slate-300">
                {!isAllocating ? (
                  <button
                    type="button"
                    disabled={activeAssignableTickets.length === 0}
                    onClick={() => openAllocationForm(d.department_id, suggestedOfficers)}
                    className="btn"
                  >
                    <span>
                      {activeAssignableTickets.length === 0
                        ? "No open complaints to assign"
                        : "Assign a complaint"}
                    </span>
                  </button>
                ) : (
                  <div className="p-3 rounded bg-brand-50/70 border border-brand-300 space-y-2">
                    <div className="font-semibold text-slate-900">
                      Assign to {d.department_name}
                    </div>
                    <select
                      aria-label="Complaint"
                      value={selectedTicketId}
                      onChange={(e) => setSelectedTicketId(e.target.value)}
                      className="field"
                    >
                      {activeAssignableTickets.map((t) => (
                        <option key={t.grievance_id} value={t.grievance_id}>
                          {t.grievance_id}, {t.broad_location_taluka}: {t.ai_summary.slice(0, 55)}
                        </option>
                      ))}
                    </select>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <select
                        aria-label="Officer"
                        value={selectedOfficerName}
                        onChange={(e) => setSelectedOfficerName(e.target.value)}
                        className="field"
                      >
                        {suggestedOfficers.map((roleName) => (
                          <option key={roleName} value={roleName}>
                            {roleName}
                          </option>
                        ))}
                      </select>
                      <input
                        type="text"
                        aria-label="Or type an officer's name"
                        value={customOfficerName}
                        onChange={(e) => setCustomOfficerName(e.target.value)}
                        placeholder="Or type an officer's name"
                        className="field"
                      />
                    </div>

                    <input
                      type="text"
                      aria-label="Reason or instruction"
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="Reason or instruction"
                      className="field"
                    />

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void submitAllocation(d.department_id)}
                        className="btn btn-primary"
                      >
                        {busy ? "Assigning…" : "Assign"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setAllocatingDeptId(null)}
                        className="btn"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
              </div>
      </>
    );
  };

  return (
    <div className="space-y-6 text-sm">
      <div className="room flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Officers and teams</h1>
          <p className="mt-1 text-sm text-slate-600">
            {departments.length} departments, what each one handles, and their open complaints.
          </p>
        </div>

        <div className="relative max-sm:w-full">
          <Search className="w-3.5 h-3.5 text-slate-600 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            aria-label="Search department or problem"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search department or problem"
            className="field pl-8 sm:w-72"
          />
        </div>
      </div>

      {feedback && (
        <div role="status" className="p-3 rounded border border-brand-300 bg-brand-50 text-brand-900 font-medium">
          {feedback}
        </div>
      )}

      <div className="grid items-start gap-x-10 xl:grid-cols-[25rem_minmax(0,1fr)]">
        <ul className="divide-y divide-slate-200 border-y border-slate-200">
          {filtered.map((entry) => {
            const { department: d, openTickets, urgentCount } = entry;
            const on = entry === shown;
            return (
              <li key={d.department_id}>
                <button
                  type="button"
                  className="team-row"
                  aria-expanded={wide ? undefined : on}
                  aria-current={(wide && on) || undefined}
                  onClick={() => setShownId(on && !wide ? "" : d.department_id)}
                >
                  <KindIcon department={d.department_id} />
                  <span className="min-w-0 truncate font-semibold">{d.department_name}</span>
                  <span className={`whitespace-nowrap ${openTickets.length ? "" : "text-slate-600"}`}>
                    <strong className="font-semibold">{openTickets.length}</strong> open
                    {urgentCount > 0 && <strong className="font-semibold text-rose-700">, {urgentCount} urgent</strong>}
                  </span>
                </button>
                {!wide && on && <div className="px-3 pb-6 pt-2">{detail(entry)}</div>}
              </li>
            );
          })}
        </ul>
        {wide && shown && (
          <section className="sticky top-32 max-h-[calc(100dvh-9rem)] overflow-y-auto rounded-lg bg-ground p-8" aria-label={shown.department.department_name}>
            <h2 className="page-title">{shown.department.department_name}</h2>
            {detail(shown)}
          </section>
        )}
      </div>
    </div>
  );
}
