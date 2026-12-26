import { CheckCircle2, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { LoadFailed } from "../components/ui";
import { api, type AuditLogEntry } from "../lib/api";
import { formatActorPlain } from "../lib/plainEnglish";

interface AuditLogsPageProps {
  token: string;
}

export function AuditLogsPage({ token }: AuditLogsPageProps) {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [chainValid, setChainValid] = useState<boolean | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [filterId, setFilterId] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await api.getAuditLogs(token, filterId.trim() || undefined);
        if (!active) return;
        setLogs(res.logs);
        setChainValid(res.chain_valid);
        setFailed(false);
      } catch {
        // Without an answer from the server, never claim that the log is intact.
        if (active) {
          setFailed(true);
          setChainValid(null);
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [token, filterId, attempt]);

  return (
    <div className="space-y-6 text-sm">
      <header>
        <h1 className="page-title">Decision log</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          Every decision by an officer, a citizen or the AI. If an entry is changed later, the check below fails.
        </p>
      </header>

      <div className="panel p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {chainValid === null ? (
            <span className="px-2.5 py-1 text-slate-600">{failed ? "Not checked" : "Checking"}</span>
          ) : chainValid ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-brand-50 text-brand-800 font-semibold">
              <CheckCircle2 className="w-4 h-4" />
              No entry has been changed
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-rose-100 text-rose-800 font-semibold">
              <ShieldAlert className="w-4 h-4" />
              An entry was changed after it was recorded
            </span>
          )}
          {!failed && <span className="text-slate-700">{logs.length} entries</span>}
        </div>

        <input
          type="text"
          value={filterId}
          onChange={(e) => setFilterId(e.target.value)}
          placeholder="Filter by complaint number"
          className="field w-64"
        />
      </div>

      {loading ? (
        <div className="text-slate-700">Loading the decision log…</div>
      ) : failed ? (
        <LoadFailed what="The decision log" onRetry={() => setAttempt((n) => n + 1)} />
      ) : logs.length === 0 ? (
        <div className="panel p-8 text-center text-slate-700">
          No decisions match.
        </div>
      ) : (
        <div className="panel overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-300 bg-slate-50 text-slate-600 text-xs">
                <th className="p-3">Complaint</th>
                <th className="p-3">Who</th>
                <th className="p-3">What happened</th>
                <th className="p-3">Rule used</th>
                <th className="p-3">Check code</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {logs.map((entry) => (
                <tr key={entry.id} className="align-top hover:bg-slate-50">
                  <td className="p-3 whitespace-nowrap">
                    <div className="font-mono font-semibold text-slate-900">
                      {entry.grievance_id}
                    </div>
                    <div className="text-xs text-slate-600">
                      #{entry.id} · {new Date(entry.created_at).toLocaleString()}
                    </div>
                  </td>
                  <td className="p-3 whitespace-nowrap">
                    <span
                      className={`px-1.5 py-0.5 rounded text-xs font-semibold ${
                        entry.actor === "AI_SYSTEM"
                          ? "bg-brand-100 text-brand-800"
                          : entry.actor === "HUMAN_OFFICER"
                            ? "bg-brand-100 text-brand-800"
                            : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {formatActorPlain(entry.actor)}
                    </span>
                    <div className="text-slate-800 font-medium mt-1">{entry.agent_or_user_name}</div>
                    <div className="text-xs text-slate-700">
                      {entry.model_name || ""}
                      {typeof entry.confidence_score === "number"
                        ? ` · ${(entry.confidence_score * 100).toFixed(0)}%`
                        : ""}
                    </div>
                  </td>
                  <td className="p-3 min-w-56 max-w-sm text-slate-800 leading-relaxed">
                    <div className="font-semibold text-slate-900">{entry.decision_summary}</div>
                    <div className="text-xs font-mono text-slate-600 mt-0.5">{entry.action}</div>
                  </td>
                  <td className="p-3 max-w-[220px] text-xs text-slate-600 break-words">
                    {entry.policy_rule_applied}
                  </td>
                  <td className="p-3 font-mono text-xs text-slate-700 whitespace-nowrap">
                    {entry.entry_hash.slice(0, 14)}...
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
