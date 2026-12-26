import { useDistrict } from "./lib/district";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { Layout, TAB_TITLES, type AdminTab } from "./components/Layout";
import { LoadFailed, PageSkeleton, ShortcutHelp, Toast, type ToastState } from "./components/ui";
import {
  api,
  subscribeAdminEvents,
  type Category,
  type Department,
  type Grievance,
  type LiveStreamStatus,
} from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { exportQueueBriefCsv, isLate, needsOfficerDecision } from "./lib/plainEnglish";
import { CommandOverviewPage } from "./pages/CommandOverviewPage";
import { QueuePage } from "./pages/QueuePage";

const AuditLogsPage = lazy(() => import("./pages/AuditLogsPage").then((m) => ({ default: m.AuditLogsPage })));
const CaseDetailPage = lazy(() => import("./pages/CaseDetailPage").then((m) => ({ default: m.CaseDetailPage })));
const CommandAssistantPage = lazy(() =>
  import("./pages/CommandAssistantPage").then((m) => ({ default: m.CommandAssistantPage }))
);
const CommandGuidePage = lazy(() => import("./pages/CommandGuidePage").then((m) => ({ default: m.CommandGuidePage })));
const DuplicatesPage = lazy(() => import("./pages/DuplicatesPage").then((m) => ({ default: m.DuplicatesPage })));
const HistoryDatasetPage = lazy(() =>
  import("./pages/HistoryDatasetPage").then((m) => ({ default: m.HistoryDatasetPage }))
);
const HotspotMapPage = lazy(() => import("./pages/HotspotMapPage").then((m) => ({ default: m.HotspotMapPage })));
const OfficersTeamsPage = lazy(() =>
  import("./pages/OfficersTeamsPage").then((m) => ({ default: m.OfficersTeamsPage }))
);
const OutreachHubPage = lazy(() => import("./pages/OutreachHubPage").then((m) => ({ default: m.OutreachHubPage })));
const SlaAlertsPage = lazy(() => import("./pages/SlaAlertsPage").then((m) => ({ default: m.SlaAlertsPage })));

/** Every page and case has an address, so refresh, Back and shared links work. */
function readRoute(): { tab: AdminTab; ticketId: string | null } {
  const [tab, id] = window.location.hash.replace(/^#\/?/, "").split("/");
  if (tab === "case" && id) return { tab: "queue", ticketId: decodeURIComponent(id) };
  return { tab: tab in TAB_TITLES ? (tab as AdminTab) : "overview", ticketId: null };
}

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
  const district = useDistrict();

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const submitted = passcode;
    setPasscode("");
    if (!submitted.trim()) return;
    await onLogin(submitted);
  };

  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <section className="flex flex-col justify-between gap-10 bg-brand-900 px-6 py-8 text-white lg:px-12 lg:py-12">
        <div className="flex items-center gap-3">
          <img src="/logo.png" alt="" width={40} height={40} className="rounded-lg" />
          <span className="font-display text-lg font-semibold">Nivaran</span>
        </div>
        <div>
          <p className="max-w-[16ch] font-display text-[2.5rem] font-semibold leading-[3rem]" lang="mr">
            प्रत्येक तक्रारीला उत्तर मिळते.
          </p>
          <p className="mt-4 text-brand-200">Every complaint gets an answer.</p>
        </div>
        <p className="text-sm text-brand-200">{district && `Grievance redressal for ${district.name.en} district`}</p>
      </section>
      <section className="grid place-items-center px-6 py-12">
        <form onSubmit={(e) => void handleSubmit(e)} className="w-full max-w-sm">
          <h1 className="page-title">Officer sign in</h1>
          <label htmlFor="officer-passcode" className="label mt-8">
            Passcode
          </label>
          <input
            id="officer-passcode"
            type="password"
            autoComplete="current-password"
            required
            autoFocus
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            aria-describedby={error ? "login-error" : undefined}
            className="field"
          />
          {error && (
            <p id="login-error" role="alert" className="mt-2 text-sm text-rose-700">
              {error}
            </p>
          )}
          <button type="submit" disabled={loading || !passcode.trim()} className="btn btn-primary mt-6 w-full">
            {loading ? "Signing in" : "Sign in"}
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
    departmentId,
    loading: authLoading,
    error: authError,
    login,
    signOut,
    getSessionId,
    isSessionCurrent,
    getActiveToken,
  } = useAuth();
  const [route, setRoute] = useState(readRoute);
  const { tab: activeTab, ticketId: activeTicketId } = route;
  const goTo = useCallback((path: string) => {
    window.location.hash = `/${path}`;
  }, []);
  const openCase = useCallback((id: string) => goTo(`case/${encodeURIComponent(id)}`), [goTo]);
  const [showShortcuts, setShowShortcuts] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);
  const notify = useCallback(
    (text: string, undo?: () => void) => setToast({ id: Date.now(), text, undo }),
    []
  );
  const [loaded, setLoaded] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [queueDeptFilter, setQueueDeptFilter] = useState("");
  const [queueSearchFilter, setQueueSearchFilter] = useState("");
  const [queue, setQueue] = useState<Grievance[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [runningDemo, setRunningDemo] = useState(false);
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
      setLoaded(true);
      setLoadFailed(false);
      if (!categoriesRef.current.length) setCategories(catData);
      if (!departmentsRef.current.length) setDepartments(deptData);
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      setLoadFailed(true);
      if (!silent) notify(err instanceof Error ? err.message : "Complaints could not be loaded.");
    } finally {
      if (!silent && isSessionCurrent(reqSession)) setRefreshing(false);
    }
  }, [getActiveToken, getSessionId, isSessionCurrent, notify]);

  const loadCoreRef = useRef(loadCore);
  loadCoreRef.current = loadCore;

  useEffect(() => {
    if (token) {
      void loadCore(false);
    } else {
      setQueue([]);
      setLoaded(false);
      setLoadFailed(false);
      setQueueDeptFilter("");
      setQueueSearchFilter("");
      setToast(null);
      setRefreshing(false);
      setRunningDemo(false);
      setLiveStatus("connecting");
    }
  }, [token, loadCore]);

  // Keep trying after a failed load, so the list comes back without a click.
  useEffect(() => {
    if (!token || !loadFailed) return;
    const timer = setInterval(() => void loadCoreRef.current(true), 5000);
    return () => clearInterval(timer);
  }, [token, loadFailed]);

  useEffect(() => {
    if (!token || !isSessionCurrent(sessionId)) return;
    const streamSessionId = sessionId;
    let debounceTimer: ReturnType<typeof setTimeout> | null = null;
    let wasDown = false;
    const unsubscribe = subscribeAdminEvents(
      () => (isSessionCurrent(streamSessionId) ? getActiveToken() : null),
      {
        onStatusChange: (status) => {
          if (!isSessionCurrent(streamSessionId)) return;
          setLiveStatus(status);
          if (status === "reconnecting") wasDown = true;
          else if (status === "live" && wasDown) {
            // Whatever happened while the line was down was not announced, so read it all again.
            wasDown = false;
            void loadCoreRef.current(true);
            setLiveVersion((v) => v + 1);
          }
        },
        onEvent: (event) => {
          if (!isSessionCurrent(streamSessionId)) return;
          // Lists refresh quietly. Only a reopened case is worth interrupting for.
          if (event.type === "grievance_disputed" && typeof event.data?.message === "string") {
            notify(event.data.message);
          }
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
  }, [token, sessionId, getActiveToken, isSessionCurrent, notify]);

  const handleSelectTab = (tab: AdminTab) => {
    if (tab !== "queue") {
      setQueueDeptFilter("");
      setQueueSearchFilter("");
    }
    goTo(tab);
  };

  const handleOpenFilteredQueue = (filter: { deptId?: string; search?: string }) => {
    setQueueDeptFilter(filter.deptId || "");
    setQueueSearchFilter(filter.search || "");
    goTo("queue");
  };

  const handleRunDemo = async () => {
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !isSessionCurrent(reqSession)) return;
    setRunningDemo(true);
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
      notify(`${res.created_count} demo cases created.`);
      void loadCore();
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      notify(err instanceof Error ? err.message : "Demo run failed");
    } finally {
      if (isSessionCurrent(reqSession)) setRunningDemo(false);
    }
  };

  const handleTicketUpdated = useCallback(
    (updated: Grievance) => {
      if (!isSessionCurrent(sessionId)) return;
      setQueue((prev) => {
        if (!isSessionCurrent(sessionId)) return prev;
        // A case that moved to another department leaves this desk's list.
        if (departmentId && updated.department_id !== departmentId) {
          return prev.filter((item) => item.grievance_id !== updated.grievance_id);
        }
        return prev.map((item) => (item.grievance_id === updated.grievance_id ? updated : item));
      });
    },
    [sessionId, isSessionCurrent, departmentId]
  );

  const handleRefreshFromChild = useCallback(
    (silent = false) => {
      if (!isSessionCurrent(sessionId)) return;
      void loadCore(silent);
    },
    [sessionId, isSessionCurrent, loadCore]
  );

  useEffect(() => {
    // Come back to the same place in a list; start at the top of a new page.
    const places = new Map<string, number>();
    const onHashChange = (event: HashChangeEvent) => {
      places.set(new URL(event.oldURL).hash, window.scrollY);
      setRoute(readRoute());
      const isCase = window.location.hash.startsWith("#/case/");
      const top = isCase ? 0 : (places.get(window.location.hash) ?? 0);
      requestAnimationFrame(() => window.scrollTo({ top }));
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  useEffect(() => {
    if (!token) return;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (target.closest("input, textarea, select, dialog, [contenteditable]")) return;
      const key = event.key.toLowerCase();
      if (key === "?") setShowShortcuts(true);
      else if (key === "/") {
        event.preventDefault();
        goTo("queue");
        setTimeout(() => document.getElementById("queue-search")?.focus(), 60);
      } else if (key === "j" || key === "k") {
        const rows = [...document.querySelectorAll<HTMLElement>("[data-case-row]")];
        const at = rows.indexOf(document.activeElement as HTMLElement);
        rows[at < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, at + (key === "j" ? 1 : -1)))]?.focus();
      } else if (key === "escape" && readRoute().ticketId) goTo("queue");
      else if (key === "a") document.getElementById("case-department")?.focus();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [token, goTo]);

  if (!token) {
    return <OfficerLoginCard loading={authLoading} error={authError} onLogin={login} />;
  }

  const stats = {
    needsDecision: queue.filter(needsOfficerDecision).length,
    slaAtRisk: queue.filter(isLate).length,
    clusters: new Set(queue.map((g) => g.duplicate_group_id).filter(Boolean)).size,
  };

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={handleSelectTab}
      officerName={officerName}
      isSupervisor={!departmentId}
      stats={stats}
      refreshing={refreshing}
      runningDemo={runningDemo}
      liveStatus={liveStatus}
      onRefresh={() => void loadCore(false)}
      onRunDemo={() => void handleRunDemo()}
      onShowShortcuts={() => setShowShortcuts(true)}
      onExportCsv={() => exportQueueBriefCsv(queue, catMap, deptMap)}
      onSignOut={() => {
        signOut();
        handleSelectTab("overview");
        setQueue([]);
      }}
    >
      <Suspense fallback={<PageSkeleton />}>
      <div key={activeTicketId ?? activeTab} className="page-in">
      {activeTicketId ? (
        <CaseDetailPage
          grievanceId={activeTicketId}
          token={token}
          categories={categories}
          departments={departments}
          key={activeTicketId}
          notify={notify}
          deskDepartmentId={departmentId}
          listedAt={queue.find((g) => g.grievance_id === activeTicketId)?.updated_at}
          onBack={() => goTo("queue")}
          onTicketUpdated={handleTicketUpdated}
          onSelectTicketId={(id) => openCase(id)}
        />
      ) : (
        <>
          {!loaded && loadFailed && ["overview", "queue", "teams", "outreach"].includes(activeTab) ? (
            <LoadFailed what="Complaints" onRetry={() => void loadCore(false)} />
          ) : null}
          {activeTab === "overview" && (loaded || !loadFailed) && (
            <CommandOverviewPage
              token={token}
              queue={queue}
              loading={!loaded}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => openCase(g.grievance_id)}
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
              onOpenTicketId={(id) => openCase(id)}
              onNavigateTab={handleSelectTab}
            />
          )}
          {activeTab === "outreach" && (loaded || !loadFailed) && (
            <OutreachHubPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onOpenTicketId={(id) => openCase(id)}
            />
          )}
          {activeTab === "queue" && (loaded || !loadFailed) && (
            <QueuePage
              queue={queue}
              loading={!loaded}
              categories={categories}
              departments={departments}
              initialDeptFilter={queueDeptFilter}
              initialSearch={queueSearchFilter}
              onSelectTicket={(g) => openCase(g.grievance_id)}
            />
          )}
          {activeTab === "teams" && (loaded || !loadFailed) && (
            <OfficersTeamsPage
              token={token}
              queue={queue}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => openCase(g.grievance_id)}
              onTicketUpdated={handleTicketUpdated}
            />
          )}
          {activeTab === "duplicates" && (
            <DuplicatesPage
              token={token}
              notify={notify}
              categories={categories}
              onRefreshParent={() => handleRefreshFromChild(false)}
              onSelectTicketId={(id) => openCase(id)}
            />
          )}
          {activeTab === "sla" && (
            <SlaAlertsPage
              token={token}
              notify={notify}
              categories={categories}
              departments={departments}
              liveVersion={liveVersion}
              isSupervisor={!departmentId}
              onOpenCaseId={openCase}
              onRefreshParent={() => handleRefreshFromChild(true)}
              onSelectTicket={(g) => openCase(g.grievance_id)}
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
      </div>
      </Suspense>
      <ShortcutHelp open={showShortcuts} onClose={() => setShowShortcuts(false)} />
      <Toast toast={toast} onClose={() => setToast(null)} />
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
