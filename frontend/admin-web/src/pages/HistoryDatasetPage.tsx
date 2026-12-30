import { useDistrict } from "../lib/district";
import { Segments } from "../components/Segments";
import { Search } from "lucide-react";
import { LoadFailed, priorityLabel } from "../components/ui";
import { formatDay } from "../lib/plainEnglish";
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

  const talukas = useDistrict()?.talukas.map((t) => t.name) ?? [];

  return (
    <div className="space-y-6 text-sm">
      <div className="room flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Past cases and policies</h1>
          <p className="mt-1 text-sm text-slate-600">
            The district records used to choose departments and predict delays.
          </p>
        </div>

        <Segments>
          <button type="button" className="choice" aria-pressed={subTab === "history"} onClick={() => setSubTab("history")}>
            Past cases
          </button>
          <button type="button" className="choice" aria-pressed={subTab === "policies"} onClick={() => setSubTab("policies")}>
            Category rules
          </button>
        </Segments>
      </div>

      {subTab === "history" ? (
        <div className="space-y-3">
          <div className="panel p-3 flex flex-wrap items-center gap-2.5">
            <div className="relative w-full sm:w-60">
              <Search className="w-3.5 h-3.5 text-slate-600 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                aria-label="Search past complaints"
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
              aria-label="Category"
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
              aria-label="Taluka"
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

          {error && <LoadFailed what="The past cases" onRetry={() => void loadHistory()} />}

          {loading ? (
            <div className="p-6 text-slate-700">Loading past cases…</div>
          ) : error ? null : history.length === 0 ? (
            <div className="panel p-6 text-slate-600 text-xs">
              No past cases match these filters.
            </div>
          ) : (
            <ol className="@container panel divide-y divide-slate-200">
              {history.map((h) => (
                <li key={h.grievance_id} className="record">
                  <div>
                    <span className="font-semibold">{h.grievance_id}</span>
                    <span className="block text-xs text-slate-600">{formatDay(h.submission_date, { year: "numeric" })}</span>
                  </div>
                  <div className="prose-line">
                    <p className="font-semibold">{h.subcategory}</p>
                    <p>{h.complaint_text}</p>
                    {h.resolution_text && <p className="mt-1 text-slate-600">What was done: {h.resolution_text}</p>}
                  </div>
                  <div className="text-xs text-slate-600">
                    <span className="block text-sm font-semibold text-slate-900">{h.status}</span>
                    {h.broad_location_locality}, {h.broad_location_taluka}
                    <span className="block">{deptMap.get(h.department_id)?.department_name || h.department_id}</span>
                    <span className="block">
                      {h.sla_days} {h.sla_days === 1 ? "day" : "days"} allowed
                    </span>
                    {h.citizen_feedback && !/^not yet/i.test(h.citizen_feedback) && <span className="block">Citizen: {h.citizen_feedback.toLowerCase()}</span>}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </div>
      ) : (
        <ul className="@container panel divide-y divide-slate-200">
          {categories.map((c) => (
            <li key={c.category_id} className="record">
              <div>
                <span className="font-semibold">
                  {c.sla_days} {c.sla_days === 1 ? "day" : "days"}
                </span>
                <span className="block text-xs text-slate-600">{priorityLabel(c.default_priority)}</span>
              </div>
              <div className="prose-line">
                <p className="font-semibold">{c.subcategory}</p>
                <p className="text-slate-600">{c.policy_note}</p>
              </div>
              <div className="text-xs text-slate-600">
                <span className="block text-sm font-semibold text-slate-900">{c.responsible_department}</span>
                {[c.auto_resolution_allowed ? "Can be sent automatically" : "An officer must review", c.sensitive && "sensitive", c.identity_hiding && "identity hidden"]
                  .filter(Boolean)
                  .join(", ")}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
