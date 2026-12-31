import { useCallback, useEffect, useMemo, useState } from "react";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Category, type DuplicateGroup } from "../lib/api";
import { formatAnswers, formatStatusBadge, formatDay } from "../lib/plainEnglish";

interface DuplicatesPageProps {
  token: string;
  categories: Category[];
  notify: (text: string, undo?: () => void) => void;
  onRefreshParent: () => void;
  onSelectTicketId: (id: string) => void;
  /** Only groups with one of these complaints. Without it: all. */
  only?: Set<string>;
}

export function DuplicatesPage({
  token,
  categories,
  notify,
  onRefreshParent,
  onSelectTicketId,
  only,
}: DuplicatesPageProps) {
  const [all, setGroups] = useState<DuplicateGroup[] | null>(null);
  const groups = useMemo(() => all && (only ? all.filter((g) => g.tickets.some((t) => only.has(t.grievance_id))) : all), [all, only]);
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
    const before = all;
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
      <header className="room">
        <h1 className="page-title">Similar reports</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          People in the same area reported the same kind of problem. Decide whether one team can fix
          them together. Every citizen keeps their own complaint and updates.
        </p>
      </header>

      {failed ? (
        <LoadFailed what="The similar reports" onRetry={() => void load()} />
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
            <section key={group.group_id} className="panel px-5 pb-5">
              <div className="flex flex-wrap items-start justify-between gap-4 py-5">
                <div>
                  <h2 className="section-title">
                    {catMap.get(group.category_id)?.subcategory || group.category_id}
                  </h2>
                  <p className="text-sm text-slate-600">
                    {[group.broad_location_locality, group.broad_location_taluka].filter(Boolean).join(", ")},{" "}
                    {group.tickets.length} complaints
                  </p>
                  {formatAnswers(group) && <p className="mt-2 text-sm font-semibold">{formatAnswers(group)}</p>}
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
              {/* Side by side, because the question is whether they are the same. */}
              <div className="grid gap-4 sm:grid-cols-[repeat(auto-fit,minmax(17rem,1fr))]">
                {group.tickets.map((ticket) => {
                  const status = formatStatusBadge(ticket.status);
                  return (
                    <article key={ticket.grievance_id} className="flex flex-col rounded-xl bg-brand-50 p-5">
                      <p className="flex items-center justify-between gap-3 text-sm">
                        <span>
                          <strong className="font-semibold">{ticket.grievance_id}</strong>, {formatDay(ticket.created_at)}
                        </span>
                        <span className={`tag shrink-0 ${status.className}`}>{status.label}</span>
                      </p>
                      <p className="mb-5 mt-3 text-lg">{ticket.ai_summary}</p>
                      <div className="mt-auto flex flex-wrap gap-2">
                        <button type="button" data-case-row className="btn" onClick={() => onSelectTicketId(ticket.grievance_id)}>
                          Read it
                        </button>
                        <button
                          type="button"
                          className="btn btn-quiet"
                          aria-label={`Not this one: ${ticket.grievance_id}`}
                          disabled={busyId === group.group_id}
                          onClick={() => void takeOut(group, ticket.grievance_id)}
                        >
                          Not this one
                        </button>
                      </div>
                    </article>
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
