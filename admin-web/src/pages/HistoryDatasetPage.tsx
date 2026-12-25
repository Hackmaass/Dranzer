import { Search } from "lucide-react";
import { priorityLabel } from "../components/ui";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Category, type Department, type HistoricalGrievance } from "../lib/api";

interface HistoryDatasetPageProps {
  token: string;
  categories: Category[];
  departments: Department[];
}

const PAGE_SIZE = 100;
const FULL_ARCHIVE_LIMIT = 800;

export function HistoryDatasetPage({
  token,
  categories,
  departments,
}: HistoryDatasetPageProps) {
  const [subTab, setSubTab] = useState<"history" | "policies">("history");
  const [history, setHistory] = useState<HistoricalGrievance[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [catFilter, setCatFilter] = useState("");
  const [talukaFilter, setTalukaFilter] = useState("");
  const [queryText, setQueryText] = useState("");
  const [page, setPage] = useState(0);
  const [showAll, setShowAll] = useState(false);

  const deptMap = useMemo(
    () => new Map(departments.map((d) => [d.department_id, d])),
    [departments]
  );

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const limit = showAll ? FULL_ARCHIVE_LIMIT : PAGE_SIZE;
      const offset = showAll ? 0 : page * PAGE_SIZE;
      const params: Record<string, string> = {
        limit: String(limit),
        offset: String(offset),
      };
      if (catFilter) params.category_id = catFilter;
      if (talukaFilter) params.taluka = talukaFilter;
      if (queryText.trim()) params.q = queryText.trim();
      setHistory(await api.getHistory(token, params));
    } catch (err) {
      setHistory([]);
      setError(err instanceof Error ? err.message : "Failed to load historical records");
    } finally {
      setLoading(false);
    }
  }, [token, catFilter, talukaFilter, queryText, page, showAll]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  const talukas = [
    "Nanded",
    "Ardhapur",
    "Mudkhed",
    "Bhokar",
    "Biloli",
    "Degloor",
    "Kandhar",
    "Loha",
    "Naigaon",
    "Hadgaon",
    "Kinwat",
    "Mahur",
    "Dharmabad",
    "Umri",
    "Himayatnagar",
    "Mukhed",
  ];

  return (
    <div className="space-y-6 text-sm">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Past cases and policies</h1>
          <p className="mt-1 text-sm text-slate-600">
            The district records used to choose departments and predict delays.
          </p>
        </div>

        <div className="flex rounded-lg border border-slate-400 overflow-hidden bg-white">
          <button
            type="button"
            onClick={() => setSubTab("history")}
            className={`min-h-10 px-4 font-semibold ${
              subTab === "history" ? "bg-brand-600 text-white" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Past cases
          </button>
          <button
            type="button"
            onClick={() => setSubTab("policies")}
            className={`min-h-10 px-4 font-semibold ${
              subTab === "policies" ? "bg-brand-600 text-white" : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Category rules
          </button>
        </div>
      </div>

      {subTab === "history" ? (
        <div className="space-y-3">
          <div className="panel p-3 flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-60">
              <Search className="w-3.5 h-3.5 text-slate-600 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={queryText}
                onChange={(e) => {
                  setQueryText(e.target.value);
                  setPage(0);
                }}
                placeholder="Search past complaints"
                className="field pl-8"
              />
            </div>

            <select
              value={catFilter}
              onChange={(e) => {
                setCatFilter(e.target.value);
                setPage(0);
              }}
              className="field sm:w-52"
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c.category_id} value={c.category_id}>
                  {c.subcategory}
                </option>
              ))}
            </select>

            <select
              value={talukaFilter}
              onChange={(e) => {
                setTalukaFilter(e.target.value);
                setPage(0);
              }}
              className="field sm:w-52"
            >
              <option value="">All talukas</option>
              {talukas.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>

            <div className="ml-auto flex flex-wrap items-center gap-2 text-slate-700 text-xs">
              <span>
                {history.length === 0
                  ? "No records"
                  : `Showing ${(showAll ? 0 : page * PAGE_SIZE) + 1}–${
                      (showAll ? 0 : page * PAGE_SIZE) + history.length
                    }`}
              </span>
              {!showAll && (
                <>
                  <button
                    type="button"
                    disabled={page === 0 || loading}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    className="btn"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={history.length < PAGE_SIZE || loading}
                    onClick={() => setPage((p) => p + 1)}
                    className="btn"
                  >
                    Next
                  </button>
                </>
              )}
              <button
                type="button"
                disabled={loading}
                onClick={() => {
                  setShowAll((prev) => !prev);
                  setPage(0);
                }}
                className="btn"
              >
                {showAll ? "Show pages" : "Show all"}
              </button>
            </div>
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-center justify-between gap-3 text-xs text-red-800">
              <span>Past cases could not be loaded. {error}</span>
              <button
                type="button"
                onClick={() => void loadHistory()}
                className="px-3 py-1.5 rounded-lg bg-red-600 text-white font-semibold hover:bg-red-700"
              >
                Retry
              </button>
            </div>
          )}

          {loading ? (
            <div className="p-6 text-slate-700">Loading past cases…</div>
          ) : error ? null : history.length === 0 ? (
            <div className="panel p-6 text-slate-600 text-xs">
              No past cases match these filters.
            </div>
          ) : (
            <div className="panel overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-300 bg-slate-50 text-slate-600 text-xs">
                    <th className="p-3">Case</th>
                    <th className="p-3">Complaint</th>
                    <th className="p-3">What was done</th>
                    <th className="p-3">Place and deadline</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {history.map((h) => (
                    <tr key={h.grievance_id} className="align-top hover:bg-slate-50">
                      <td className="p-3 whitespace-nowrap">
                        <div className="font-mono font-semibold text-slate-900">{h.grievance_id}</div>
                        <div className="text-xs text-slate-700 mt-0.5">{h.subcategory}</div>
                        <div className="text-xs text-slate-700">
                          {deptMap.get(h.department_id)?.department_name || h.department_id}
                        </div>
                      </td>
                      <td className="p-3 max-w-xs text-slate-800">{h.complaint_text}</td>
                      <td className="p-3 max-w-xs">
                        <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-800 font-medium text-xs">
                          {h.status}
                        </span>
                        <div className="text-slate-700 mt-1">
                          {h.resolution_text || "No details recorded."}
                        </div>
                        {h.citizen_feedback && (
                          <div className="text-xs text-slate-700 mt-0.5">
                            Citizen feedback: {h.citizen_feedback}
                          </div>
                        )}
                      </td>
                      <td className="p-3 whitespace-nowrap text-slate-600">
                        <div>
                          {h.broad_location_locality}, {h.broad_location_taluka}
                        </div>
                        <div className="text-xs text-slate-700">
                          {h.sla_days} days allowed · {h.submission_date}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="panel overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-300 bg-slate-50 text-slate-600 text-xs">
                <th className="p-3">Category</th>
                <th className="p-3">Department</th>
                <th className="p-3">Time allowed</th>
                <th className="p-3">Handling rule</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {categories.map((c) => (
                <tr key={c.category_id} className="align-top hover:bg-slate-50">
                  <td className="p-3">
                    <div className="font-semibold text-slate-900">
                      {c.subcategory}{" "}
                      <span className="font-mono text-xs text-slate-700">({c.category_id})</span>
                    </div>
                    <div className="text-xs text-slate-700">{c.category}</div>
                  </td>
                  <td className="p-3">
                    <div className="font-medium text-slate-800">{c.responsible_department}</div>
                    <div className="text-xs text-slate-700">{c.default_assignee}</div>
                  </td>
                  <td className="p-3 whitespace-nowrap">
                    <div className="font-semibold text-slate-900">{c.sla_days} day{c.sla_days === 1 ? "" : "s"}</div>
                    <div className="text-xs text-slate-700">{priorityLabel(c.default_priority)}</div>
                  </td>
                  <td className="p-3 max-w-sm">
                    <div className="flex flex-wrap gap-1 mb-1">
                      {c.sensitive && (
                        <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-900 font-semibold text-xs">
                          Sensitive
                        </span>
                      )}
                      {c.identity_hiding && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 font-semibold text-xs">
                          Identity hidden
                        </span>
                      )}
                      <span
                        className={`px-1.5 py-0.5 rounded font-semibold text-xs ${
                          c.auto_resolution_allowed
                            ? "bg-brand-100 text-brand-900"
                            : "bg-amber-100 text-amber-900"
                        }`}
                      >
                        {c.auto_resolution_allowed ? "Can be sent automatically" : "Officer must review"}
                      </span>
                    </div>
                    <div className="text-xs text-slate-600">{c.policy_note}</div>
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
