import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Landmark } from "lucide-react";
import { Layout, type AdminTab } from "./components/Layout";
import {
  api,
  subscribeAdminEvents,
  type Category,
  type Department,
  type Grievance,
  type LiveStreamStatus,
} from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { exportQueueBriefCsv, needsOfficerDecision } from "./lib/plainEnglish";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { CaseDetailPage } from "./pages/CaseDetailPage";
import { CommandAssistantPage } from "./pages/CommandAssistantPage";
import { CommandGuidePage } from "./pages/CommandGuidePage";
import { CommandOverviewPage } from "./pages/CommandOverviewPage";
import { DuplicatesPage } from "./pages/DuplicatesPage";
import { HistoryDatasetPage } from "./pages/HistoryDatasetPage";
import { HotspotMapPage } from "./pages/HotspotMapPage";
import { OfficersTeamsPage } from "./pages/OfficersTeamsPage";
import { OutreachHubPage } from "./pages/OutreachHubPage";
import { QueuePage } from "./pages/QueuePage";
import { SlaAlertsPage } from "./pages/SlaAlertsPage";

function OfficerLoginCard({
  loading,
  error,
  onLogin,
}: {
  loading: boolean;
  error: string | null;
  onLogin: (passcode: string) => Promise<boolean>;
}) {
  const [passcode, setPasscode] = useState("");

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const submitted = passcode;
    setPasscode("");
    if (!submitted.trim()) return;
    await onLogin(submitted);
  };

  return (
    <main className="command-shell min-h-screen grid place-items-center p-5">
      <section className="district-panel w-full max-w-sm p-7 space-y-4">
        <div className="command-mark size-11 grid place-items-center">
          <Landmark className="size-6" aria-hidden="true" />
        </div>
        <div className="space-y-1">
          <h1 className="district-section-title">Officer Sign In</h1>
          <p className="text-sm text-slate-700">
            Enter the server-configured Nivaran Duty Officer passcode to access the Command Centre.
          </p>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3">
          <div>
            <label htmlFor="officer-passcode" className="block text-xs font-semibold text-slate-700 mb-1">
              Officer Passcode
            </label>
            <input
              id="officer-passcode"
              type="password"
              autoComplete="current-password"
              required
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              placeholder="Enter officer demo passcode"
              className="w-full rounded-xl border border-blue-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600/20 focus:border-blue-600"
            />
          </div>

          {error && (
            <div className="p-2.5 rounded-lg border border-rose-300 bg-rose-50 text-xs font-medium text-rose-900">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !passcode.trim()}
            className="w-full px-4 py-2.5 rounded-xl bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Verifying..." : "Sign in to Command Centre"}
          </button>
        </form>
      </section>
    </main>
  );
}

function DashboardShell() {
  const {
    token,
    sessionId,
    officerName,
    loading: authLoading,
    error: authError,
    login,
    signOut,
    getSessionId,
    isSessionCurrent,
    getActiveToken,
  } = useAuth();
  const [activeTab, setActiveTab] = useState<AdminTab>("overview");
  const [activeTicketId, setActiveTicketId] = useState<string | null>(null);
  const [queueDeptFilter, setQueueDeptFilter] = useState("");
  const [queueSearchFilter, setQueueSearchFilter] = useState("");
  const [queue, setQueue] = useState<Grievance[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [runningDemo, setRunningDemo] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<LiveStreamStatus>("connecting");
  const [liveVersion, setLiveVersion] = useState(0);

  const catMap = useMemo(
    () => new Map(categories.map((c) => [c.category_id, c])),
    [categories]
  );
  const deptMap = useMemo(
    () => new Map(departments.map((d) => [d.department_id, d])),
    [departments]
  );

  // Refs prevent reference data hydration from changing loadCore identity and double-fetching queue.
  const categoriesRef = useRef(categories);
  categoriesRef.current = categories;
  const departmentsRef = useRef(departments);
  departmentsRef.current = departments;

  const loadCore = useCallback(async (silent = false) => {
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !isSessionCurrent(reqSession)) return;
    if (!silent) setRefreshing(true);
    try {
      const [qData, catData, deptData] = await Promise.all([
        api.getQueue(activeToken),
        categoriesRef.current.length
          ? Promise.resolve(categoriesRef.current)
          : api.getCategories(activeToken),
        departmentsRef.current.length
          ? Promise.resolve(departmentsRef.current)
          : api.getDepartments(activeToken),
      ]);
      if (!isSessionCurrent(reqSession)) return;
      setQueue(qData);
      if (!categoriesRef.current.length) setCategories(catData);
      if (!departmentsRef.current.length) setDepartments(deptData);
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      setBanner(err instanceof Error ? err.message : "Failed to fetch queue");
    } finally {
      if (!silent && isSessionCurrent(reqSession)) setRefreshing(false);
    }
  }, [getActiveToken, getSessionId, isSessionCurrent]);

  const loadCoreRef = useRef(loadCore);
  loadCoreRef.current = loadCore;

  useEffect(() => {
    if (token) {
      void loadCore(false);
    } else {
      setActiveTab("overview");
      setQueue([]);
      setActiveTicketId(null);
      setQueueDeptFilter("");
      setQueueSearchFilter("");
      setBanner(null);
      setRefreshing(false);
      setRunningDemo(false);
      setLiveStatus("connecting");
    }
  }, [token, loadCore]);

  useEffect(() => {
    if (!token || !isSessionCurrent(sessionId)) return;
    const streamSessionId = sessionId;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;
    const unsubscribe = subscribeAdminEvents(
      () => (isSessionCurrent(streamSessionId) ? getActiveToken() : null),
      {
        onStatusChange: (status) => {
          if (!isSessionCurrent(streamSessionId)) return;
          setLiveStatus(status);
        },
        onEvent: (event) => {
          if (!isSessionCurrent(streamSessionId)) return;
          const msg =
            typeof event.data?.message === "string" && event.data.message.trim()
              ? event.data.message
              : `Live update: ${event.type}`;
          setBanner(msg);
          if (debounceTimer) clearTimeout(debounceTimer);
          debounceTimer = setTimeout(() => {
            if (!isSessionCurrent(streamSessionId)) return;
            void loadCoreRef.current(true);
            setLiveVersion((v) => (isSessionCurrent(streamSessionId) ? v + 1 : v));
          }, 350);
        },
      }
    );
    return () => {
      if (debounceTimer) clearTimeout(debounceTimer);
      unsubscribe();
    };
  }, [token, sessionId, getActiveToken, isSessionCurrent]);

  const handleSelectTab = (tab: AdminTab) => {
    setActiveTicketId(null);
    if (tab !== "queue") {
      setQueueDeptFilter("");
      setQueueSearchFilter("");
    }
    setActiveTab(tab);
  };

  const handleOpenFilteredQueue = (filter: { deptId?: string; search?: string }) => {
    setActiveTicketId(null);
    setQueueDeptFilter(filter.deptId || "");
    setQueueSearchFilter(filter.search || "");
    setActiveTab("queue");
  };

  const handleRunDemo = async () => {
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !isSessionCurrent(reqSession)) return;
    setRunningDemo(true);
    setBanner(null);
    try {
      const res = await api.runDemoScenarios(activeToken);
      if (!isSessionCurrent(reqSession)) return;
      if (res.scenarios && res.scenarios.length > 0) {
        const created = res.scenarios.map((item) => item.grievance).reverse();
        setQueue((prev) => {
          if (!isSessionCurrent(reqSession)) return prev;
          const seen = new Set(created.map((g) => g.grievance_id));
          return [...created, ...prev.filter((g) => !seen.has(g.grievance_id))];
        });
      }
      setBanner(`Created ${res.created_count} live demonstration cases.`);
      void loadCore();
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      setBanner(err instanceof Error ? err.message : "Demo run failed");
    } finally {
      if (isSessionCurrent(reqSession)) setRunningDemo(false);
    }
  };

  const handleTicketUpdated = useCallback(
    (updated: Grievance) => {
      if (!isSessionCurrent(sessionId)) return;
      setQueue((prev) => {
        if (!isSessionCurrent(sessionId)) return prev;
        return prev.map((item) => (item.grievance_id === updated.grievance_id ? updated : item));
      });
    },
    [sessionId, isSessionCurrent]
  );

  const handleRefreshFromChild = useCallback(
    (silent = false) => {
      if (!isSessionCurrent(sessionId)) return;
      void loadCore(silent);
    },
    [sessionId, isSessionCurrent, loadCore]
  );

  if (!token) {
    return <OfficerLoginCard loading={authLoading} error={authError} onLogin={login} />;
  }

  const stats = {
    total: queue.length,
    needsDecision: queue.filter(needsOfficerDecision).length,
    sensitive: queue.filter((g) => g.sensitive || g.identity_hiding).length,
    slaAtRisk: queue.filter((g) => g.sla_alert_status !== "NONE").length,
    disputed: queue.filter((g) => g.status === "Disputed").length,
    clusters: new Set(queue.map((g) => g.duplicate_group_id).filter(Boolean)).size,
    teams: departments.length,
  };

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={handleSelectTab}
      officerName={officerName}
      stats={stats}
      refreshing={refreshing}
      runningDemo={runningDemo}
      liveStatus={liveStatus}
      onRefresh={() => void loadCore(false)}
      onRunDemo={() => void handleRunDemo()}
      onExportCsv={() => exportQueueBriefCsv(queue, catMap, deptMap)}
      onSignOut={() => {
        signOut();
        handleSelectTab("overview");
        setQueue([]);
        setBanner(null);
      }}
    >
      {banner && (
        <div className="mb-4 px-4 py-3 rounded-xl border border-emerald-300 bg-white text-sm font-medium text-slate-900 shadow-xs flex items-center justify-between">
          <span>{banner}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            className="text-xs font-semibold text-slate-600 hover:text-slate-950"
          >
            Dismiss
          </button>
        </div>
      )}

      {activeTicketId ? (
        <CaseDetailPage
          grievanceId={activeTicketId}
          token={token}
          categories={categories}
          departments={departments}
          onBack={() => setActiveTicketId(null)}
          onTicketUpdated={handleTicketUpdated}
          onSelectTicketId={(id) => setActiveTicketId(id)}
        />
      ) : (
        <>
          {activeTab === "overview" && (
            <CommandOverviewPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => setActiveTicketId(g.grievance_id)}
              onNavigateTab={handleSelectTab}
              onOpenFilteredQueue={handleOpenFilteredQueue}
            />
          )}
          {activeTab === "assistant" && (
            <CommandAssistantPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onOpenTicketId={(id) => setActiveTicketId(id)}
              onNavigateTab={handleSelectTab}
            />
          )}
          {activeTab === "outreach" && (
            <OutreachHubPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onOpenTicketId={(id) => setActiveTicketId(id)}
            />
          )}
          {activeTab === "queue" && (
            <QueuePage
              queue={queue}
              categories={categories}
              departments={departments}
              initialDeptFilter={queueDeptFilter}
              initialSearch={queueSearchFilter}
              onSelectTicket={(g) => setActiveTicketId(g.grievance_id)}
            />
          )}
          {activeTab === "teams" && (
            <OfficersTeamsPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => setActiveTicketId(g.grievance_id)}
              onTicketUpdated={handleTicketUpdated}
            />
          )}
          {activeTab === "duplicates" && (
            <DuplicatesPage
              token={token}
              categories={categories}
              onRefreshParent={() => handleRefreshFromChild(false)}
              onSelectTicketId={(id) => setActiveTicketId(id)}
            />
          )}
          {activeTab === "sla" && (
            <SlaAlertsPage
              token={token}
              categories={categories}
              departments={departments}
              liveVersion={liveVersion}
              onRefreshParent={() => handleRefreshFromChild(true)}
              onSelectTicket={(g) => setActiveTicketId(g.grievance_id)}
            />
          )}
          {activeTab === "map" && <HotspotMapPage token={token} />}
          {activeTab === "history" && (
            <HistoryDatasetPage
              token={token}
              categories={categories}
              departments={departments}
            />
          )}
          {activeTab === "audit" && <AuditLogsPage token={token} />}
          {activeTab === "guide" && (
            <CommandGuidePage
              categoriesCount={categories.length}
              departmentsCount={departments.length}
              onNavigateTab={handleSelectTab}
            />
          )}
        </>
      )}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <DashboardShell />
    </AuthProvider>
  );
}
