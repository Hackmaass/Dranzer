import { useCallback, useEffect, useMemo, useState } from "react";
import { PageSkeleton } from "../components/ui";
import { api, type Category, type DuplicateGroup } from "../lib/api";
import { formatStatusBadge } from "../lib/plainEnglish";

interface DuplicatesPageProps {
  token: string;
  categories: Category[];
  notify: (text: string, undo?: () => void) => void;
  onRefreshParent: () => void;
  onSelectTicketId: (id: string) => void;
}

export function DuplicatesPage({
  token,
  categories,
  notify,
  onRefreshParent,
  onSelectTicketId,
}: DuplicatesPageProps) {
  const [groups, setGroups] = useState<DuplicateGroup[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const catMap = useMemo(() => new Map(categories.map((c) => [c.category_id, c])), [categories]);

  const load = useCallback(async () => {
    setFailed(false);
    try {
      setGroups(await api.getDuplicates(token));
    } catch {
      setFailed(true);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const decide = async (group: DuplicateGroup, status: "CONFIRMED" | "DISMISSED") => {
    const before = groups;
    setBusyId(group.group_id);
    setGroups((all) => all?.map((g) => (g.group_id === group.group_id ? { ...g, status } : g)) ?? all);
    try {
      await api.updateDuplicateGroup(token, group.group_id, status);
      notify(status === "CONFIRMED" ? "Marked as the same problem." : "Marked as separate problems.");
      onRefreshParent();
    } catch (err) {
      setGroups(before);
      notify(err instanceof Error ? err.message : "Could not save. Please try again.");
    } finally {
      setBusyId(null);
    }
  };

  const takeOut = async (group: DuplicateGroup, grievanceId: string) => {
    setBusyId(group.group_id);
    try {
      await api.removeFromGroup(token, group.group_id, grievanceId);
      setGroups(
        (all) =>
          all?.map((g) =>
            g.group_id === group.group_id
              ? { ...g, tickets: g.tickets.filter((t) => t.grievance_id !== grievanceId) }
              : g
          ) ?? all
      );
      notify(`${grievanceId} is now separate.`);
      onRefreshParent();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not save. Please try again.");
    } finally {
      setBusyId(null);
    }
  };

  if (!groups && !failed) return <PageSkeleton />;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="page-title">Similar reports</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          People in the same area reported the same kind of problem. Decide whether one team can fix
          them together. Every citizen keeps their own complaint and updates.
        </p>
      </header>

      {failed ? (
        <div className="panel p-6">
          <p className="font-semibold">Similar reports could not be loaded.</p>
          <button type="button" className="btn mt-4" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : groups?.length === 0 ? (
        <div className="panel p-6">
          <p className="font-semibold">No similar reports right now</p>
          <p className="mt-1 text-sm text-slate-600">
            They appear here when two people report the same problem in one area within 14 days.
          </p>
        </div>
      ) : (
        groups?.map((group) => {
          const waiting = group.status === "SUGGESTED";
          return (
            <section key={group.group_id} className="panel overflow-hidden">
              <div className="flex flex-wrap items-start justify-between gap-4 p-6">
                <div>
                  <h2 className="section-title">
                    {catMap.get(group.category_id)?.subcategory || group.category_id}
                  </h2>
                  <p className="text-sm text-slate-600">
                    {[group.broad_location_locality, group.broad_location_taluka].filter(Boolean).join(", ")} ·{" "}
                    {group.tickets.length} complaints
                  </p>
                  {!waiting && (
                    <p className="mt-2 text-sm font-semibold">
                      {group.status === "CONFIRMED" ? "Marked as the same problem" : "Marked as separate problems"}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  {group.status !== "DISMISSED" && (
                    <button
                      type="button"
                      className="btn"
                      disabled={busyId === group.group_id}
                      onClick={() => void decide(group, "DISMISSED")}
                    >
                      Separate problems
                    </button>
                  )}
                  {group.status !== "CONFIRMED" && (
                    <button
                      type="button"
                      className={waiting ? "btn btn-primary" : "btn"}
                      disabled={busyId === group.group_id}
                      onClick={() => void decide(group, "CONFIRMED")}
                    >
                      Same problem
                    </button>
                  )}
                </div>
              </div>
              <div className="divide-y divide-slate-200 border-t border-slate-200">
                {group.tickets.map((ticket) => {
                  const status = formatStatusBadge(ticket.status);
                  return (
                    <div key={ticket.grievance_id} className="sm:flex sm:items-center sm:gap-2 sm:pr-4">
                    <button
                      type="button"
                      data-case-row
                      className="case-row max-sm:grid-cols-1"
                      onClick={() => onSelectTicketId(ticket.grievance_id)}
                    >
                      <span className="min-w-0">
                        <span className="block text-sm">{ticket.ai_summary}</span>
                        <span className="block text-xs text-slate-600">
                          {ticket.grievance_id} · {new Date(ticket.created_at).toLocaleDateString("en-IN")}
                        </span>
                      </span>
                      <span className={`tag justify-self-start ${status.className}`}>{status.label}</span>
                    </button>
                    <button
                      type="button"
                      className="btn shrink-0 max-sm:mb-4 max-sm:ml-6"
                      aria-label={`Take ${ticket.grievance_id} out of this group`}
                      disabled={busyId === group.group_id}
                      onClick={() => void takeOut(group, ticket.grievance_id)}
                    >
                      Not this one
                    </button>
                    </div>
                  );
                })}
              </div>
            </section>
          );
        })
      )}
    </div>
  );
}
