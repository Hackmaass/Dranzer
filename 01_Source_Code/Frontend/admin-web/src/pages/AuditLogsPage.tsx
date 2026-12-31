import { CheckCircle2, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Blocked } from "../components/CaseExtensions";
import { Disclosure, LoadFailed } from "../components/ui";
import { api, type AuditLogEntry } from "../lib/api";
import { extensions, type BlockedOrder } from "../lib/extensions";
import { formatActorPlain, formatTime } from "../lib/plainEnglish";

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
  const [blocked, setBlocked] = useState<BlockedOrder[] | "failed" | null>(null);

  useEffect(() => {
    extensions.blocked(token).then(setBlocked, () => setBlocked("failed"));
  }, [token, attempt]);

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
      <header className="room">
        <h1 className="page-title">Decision log</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          Every decision by an officer, a citizen or the AI. If an entry is changed later, the check below fails.{" "}
          <a href="#/proof" className="font-semibold underline underline-offset-4">Try it yourself</a>
        </p>
      </header>

      {blocked && (
        <section className="panel" aria-label="Orders to the AI that were blocked">
          <Disclosure title="Orders to the AI that were blocked" note={blocked === "failed" ? "Not loaded" : String(blocked.length)}>
            {blocked === "failed" ? (
              <button type="button" className="btn" onClick={() => setAttempt((n) => n + 1)}>Try again</button>
            ) : blocked.length === 0 ? (
              <p>Nobody has tried to give the AI an order in a complaint.</p>
            ) : (
              <>
                <p className="prose-line mb-4">Somebody wrote an order to the AI into a complaint, a photo or a message. It was not followed. The complaint was kept.</p>
                <div className="max-h-96 overflow-y-auto"><Blocked rows={blocked} withCase /></div>
              </>
            )}
          </Disclosure>
        </section>
      )}

      <div className="panel p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {chainValid === null ? (
            <span className="px-2.5 py-1 text-slate-600">{failed ? "Not checked" : "Checking"}</span>
          ) : chainValid ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-600 text-white font-semibold">
              <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
              No entry has been changed
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-rose-600 text-white font-semibold">
              <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
              An entry was changed after it was recorded
            </span>
          )}
          {!failed && <span className="text-slate-700">{logs.length} entries</span>}
        </div>

        <input
          type="search"
          aria-label="Filter by complaint number"
          value={filterId}
          onChange={(e) => setFilterId(e.target.value)}
          placeholder="Filter by complaint number"
          className="field sm:w-64"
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
        <ol className="@container panel divide-y divide-slate-200">
          {logs.map((entry) => (
            <li key={entry.id} className="record">
              <div>
                <a href={`#/case/${entry.grievance_id}`} className="record-link">
                  {entry.grievance_id}
                </a>
                <span className="block text-xs text-slate-600">{formatTime(entry.created_at)}</span>
              </div>
              <div className="prose-line">
                <p>{entry.decision_summary}</p>
                {entry.policy_rule_applied && <p className="mt-0.5 break-words text-xs text-slate-600">Rule: {entry.policy_rule_applied}</p>}
              </div>
              <div className="text-xs text-slate-600">
                <span className="block text-sm font-semibold text-slate-900">{entry.agent_or_user_name}</span>
                {[formatActorPlain(entry.actor), entry.model_name, typeof entry.confidence_score === "number" && `${Math.round(entry.confidence_score * 100)}% sure`]
                  .filter(Boolean)
                  .join(", ")}
                <span className="block">
                  Entry {entry.id}, code {entry.entry_hash.slice(0, 10)}
                </span>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
