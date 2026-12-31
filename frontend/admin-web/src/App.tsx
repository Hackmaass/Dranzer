import { lazy, startTransition, Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, ViewTransition } from "react";

import { DepartmentPicker, mayPick, useDepartment } from "./components/DepartmentPicker";
import { Layout } from "./components/Layout";
import { PasswordDialog } from "./components/PasswordForm";
import { LoadFailed, PageSkeleton, ShortcutHelp, Toast, type ToastState } from "./components/ui";
import {
  api,
  subscribeAdminEvents,
  type Category,
  type Department,
  type Grievance,
  type LiveStreamStatus,
  type Officer,
} from "./lib/api";
import { AuthProvider, useAuth } from "./lib/auth";
import { GUIDED } from "./lib/guided";
import { OfficeDialog, OpenedOffice } from "./components/OfficeSwitch";
import { pagesOf, TAB_TITLES, type AdminTab } from "./lib/pages";
import { useWide } from "./lib/wide";
import { exportQueueBriefCsv, isLate, needsOfficerDecision } from "./lib/plainEnglish";
import { CommandOverviewPage } from "./pages/CommandOverviewPage";
import { DeskPage } from "./pages/DeskPage";
import { MyWorkPage } from "./pages/MyWorkPage";
import { filterQueue, inOrder, QueuePage } from "./pages/QueuePage";
import { FirstPasswordPage, SignInPage } from "./pages/SignInPage";

const AuditLogsPage = lazy(() => import("./pages/AuditLogsPage").then((m) => ({ default: m.AuditLogsPage })));
const CaseDetailPage = lazy(() => import("./pages/CaseDetailPage").then((m) => ({ default: m.CaseDetailPage })));
const CommandAssistantPage = lazy(() =>
  import("./pages/CommandAssistantPage").then((m) => ({ default: m.CommandAssistantPage }))
);
const CommandGuidePage = lazy(() => import("./pages/CommandGuidePage").then((m) => ({ default: m.CommandGuidePage })));
const DrillPage = lazy(() => import("./pages/DrillPage").then((m) => ({ default: m.DrillPage })));
const DuplicatesPage = lazy(() => import("./pages/DuplicatesPage").then((m) => ({ default: m.DuplicatesPage })));
const ExtensionsPage = lazy(() => import("./pages/ExtensionsPage").then((m) => ({ default: m.ExtensionsPage })));
const HistoryDatasetPage = lazy(() =>
  import("./pages/HistoryDatasetPage").then((m) => ({ default: m.HistoryDatasetPage }))
);
const LoginsPage = lazy(() => import("./pages/LoginsPage").then((m) => ({ default: m.LoginsPage })));
const HotspotMapPage = lazy(() => import("./pages/HotspotMapPage").then((m) => ({ default: m.HotspotMapPage })));
const OfficersTeamsPage = lazy(() =>
  import("./pages/OfficersTeamsPage").then((m) => ({ default: m.OfficersTeamsPage }))
);
const OutreachHubPage = lazy(() => import("./pages/OutreachHubPage").then((m) => ({ default: m.OutreachHubPage })));
const ProofPage = lazy(() => import("./pages/ProofPage").then((m) => ({ default: m.ProofPage })));
const RulesPage = lazy(() => import("./pages/RulesPage").then((m) => ({ default: m.RulesPage })));
const SlaAlertsPage = lazy(() => import("./pages/SlaAlertsPage").then((m) => ({ default: m.SlaAlertsPage })));

const Guided = lazy(() => import("./pages/GuidedPage").then((m) => ({ default: m.Guided })));

/** Every page and case has an address, so refresh, Back and shared links work. */
function readRoute(): { tab: AdminTab; ticketId: string | null } {
  const [tab, id] = window.location.hash.replace(/^#\/?/, "").split("/");
  if (tab === "case" && id) return { tab: "queue", ticketId: decodeURIComponent(id) };
  return { tab: tab in TAB_TITLES ? (tab as AdminTab) : "overview", ticketId: null };
}

/** The pages of the office. Which of them an officer gets depends on the role. */
function DashboardShell({ officer, onChangePassword, onChangeOfficer }: { officer: Officer; onChangePassword: () => void; onChangeOfficer?: () => void }) {
  const { token, sessionId, signOut, getSessionId, isSessionCurrent, getActiveToken } = useAuth();
  const departmentId = officer.department_id;
  const [route, setRoute] = useState(readRoute);
  const top = useRef(0); // Where the page that is coming begins.
  const byKey = useRef(false); // Keys are for speed, so they move nothing on the screen.
  const { ticketId: activeTicketId } = route;
  const activeTab: AdminTab = pagesOf(officer).includes(route.tab) ? route.tab : "overview";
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
  const [cases, setQueue] = useState<Grievance[]>([]);
  const allCases = useMemo(() => inOrder(cases), [cases]);
  const [shownIds, setShownIds] = useState<string[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  // A supervisor may look at one department. Every list below then holds only its complaints.
  const { chosen, pick } = useDepartment(officer, departments);
  const chosenId = chosen?.department_id;
  const queue = useMemo(() => (chosenId ? allCases.filter((g) => g.department_id === chosenId) : allCases), [allCases, chosenId]);
  const listed = useMemo(() => (chosen ? [chosen] : departments), [chosen, departments]); // One array, or the list never comes to rest.
  const only = useMemo(() => (chosenId ? { department: chosenId, ids: new Set(queue.map((g) => g.grievance_id)) } : undefined), [chosenId, queue]);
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
  const shownLoad = useRef(0);
  const departmentsRef = useRef(departments);
  departmentsRef.current = departments;

  const newestLoad = useRef(0);
  const loadCore = useCallback(async (silent = false) => {
    const turn = ++newestLoad.current;
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !isSessionCurrent(reqSession)) return;
    if (!silent) setRefreshing(true);
    try {
      const [qData, catData, deptData] = await Promise.all([
        api.getQueue(activeToken),
        silent && categoriesRef.current.length // New rules bring new types and offices, so a real reload reads them again.
          ? Promise.resolve(categoriesRef.current)
          : api.getCategories(activeToken),
        silent && departmentsRef.current.length
          ? Promise.resolve(departmentsRef.current)
          : api.getDepartments(activeToken),
      ]);
      if (!isSessionCurrent(reqSession) || turn < shownLoad.current) return; // A slow old answer never covers a newer one.
      shownLoad.current = turn;
      // A list that changes by itself shows what came in and what moved.
      if (silent) startTransition(() => setQueue(qData));
      else setQueue(qData);
      setLoaded(true);
      setLoadFailed(false);
      setCategories(catData);
      setDepartments(deptData);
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
      filterQueue({});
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
    let pause: ReturnType<typeof setTimeout> | null = null;
    let more = false;
    let wasDown = false;
    // The first piece of news is shown at once. What follows in the same moment comes together, a moment later.
    const showNews = () => {
      if (!isSessionCurrent(streamSessionId)) return;
      if (pause) {
        more = true;
        return;
      }
      void loadCoreRef.current(true);
      setLiveVersion((v) => v + 1);
      pause = setTimeout(() => {
        pause = null;
        if (more) {
          more = false;
          showNews();
        }
      }, 700);
    };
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
          // On the page of the drill it happens all the time, and the page shows it anyway.
          if (event.type === "grievance_disputed" && readRoute().tab !== "drill" && typeof event.data?.message === "string") {
            notify(event.data.message);
          }
          showNews();
        },
      }
    );
    return () => {
      if (pause) clearTimeout(pause);
      unsubscribe();
    };
  }, [token, sessionId, getActiveToken, isSessionCurrent, notify]);

  const handleSelectTab = (tab: AdminTab) => {
    goTo(tab);
  };

  const handleOpenFilteredQueue = (filters: Parameters<typeof filterQueue>[0]) => {
    filterQueue(filters);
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
      top.current = window.location.hash.startsWith("#/case/") ? 0 : (places.get(window.location.hash) ?? 0);
      if (byKey.current) setRoute(readRoute());
      else startTransition(() => setRoute(readRoute()));
      byKey.current = false;
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  useLayoutEffect(() => {
    window.scrollTo({ top: top.current });
  }, [route]);

  const findComplaint = useCallback(() => {
    byKey.current = readRoute().tab !== "queue" || !!readRoute().ticketId;
    goTo("queue");
    setTimeout(() => document.getElementById("queue-search")?.focus(), 60);
  }, [goTo]);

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
        findComplaint();
      } else if (key === "j" || key === "k") {
        const step = key === "j" ? 1 : -1;
        const { ticketId } = readRoute();
        if (ticketId) {
          const next = neighbour.current(ticketId, step);
          if (next) {
            byKey.current = true;
            openCase(next);
          }
          return;
        }
        const rows = [...document.querySelectorAll<HTMLElement>("[data-case-row]")];
        const at = rows.indexOf(document.activeElement as HTMLElement);
        rows[at < 0 ? 0 : Math.min(rows.length - 1, Math.max(0, at + step))]?.focus();
      } else if (key === "escape" && document.querySelector('.bar details[open]')) {
        return; // Escape closes the open menu first.
      } else if (key === "escape" && readRoute().ticketId) {
        byKey.current = true;
        goTo("queue");
      } else if (key === "a") {
        const field = document.getElementById("case-department");
        field?.closest("details")?.setAttribute("open", "");
        field?.focus();
      }
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [token, goTo, openCase, findComplaint]);

  /** The case before or after this one, in the list as it is filtered now. */
  const neighbour = useRef((_id: string, _step: number): string | undefined => undefined);
  neighbour.current = (id, step) => {
    const ids = shownIds.includes(id) ? shownIds : queue.map((g) => g.grievance_id);
    const at = ids.indexOf(id);
    return at < 0 ? undefined : ids[at + step];
  };

  // Beside the list there is always a complaint. A private one is never opened by itself: somebody may stand behind the officer.
  const wide = useWide();
  const quiet = (id: string) => queue.some((g) => g.grievance_id === id && !g.sensitive && !g.identity_hiding);
  const firstId = wide && activeTab === "queue" && !activeTicketId ? shownIds.find(quiet) : undefined;
  useEffect(() => {
    if (!firstId) return;
    byKey.current = true;
    window.location.replace(`#/case/${encodeURIComponent(firstId)}`);
  }, [firstId]);

  if (!token) return null;

  const working = activeTab === "queue";
  const stats = {
    needsDecision: queue.filter(needsOfficerDecision).length,
    slaAtRisk: queue.filter(isLate).length,
    clusters: new Set(queue.map((g) => g.duplicate_group_id).filter(Boolean)).size,
  };

  const list = (
    <QueuePage
      key={chosenId ?? "all"}
      queue={queue}
      loading={!loaded}
      categories={categories}
      departments={listed}
      openId={activeTicketId ?? undefined}
      slim={wide}
      onSelectTicket={(g) => openCase(g.grievance_id)}
      onShown={setShownIds}
    />
  );

  return (
    <Layout
      activeTab={activeTab}
      caseOpen={!!activeTicketId}
      bleed={working || ["overview", "map", "assistant"].includes(activeTab)}
      onSelectTab={handleSelectTab}
      officer={officer}
      stats={stats}
      refreshing={refreshing}
      runningDemo={runningDemo}
      liveStatus={liveStatus}
      onRefresh={() => void loadCore(false)}
      onRunDemo={() => void handleRunDemo()}
      onSearch={findComplaint}
      onShowShortcuts={() => setShowShortcuts(true)}
      onChangePassword={onChangePassword}
      onChangeOfficer={onChangeOfficer}
      onExportCsv={() => exportQueueBriefCsv(allCases, catMap, deptMap)}
      onSignOut={() => {
        signOut();
        handleSelectTab("overview");
        setQueue([]);
      }}
      picker={
        mayPick(officer) && departments.length > 0 && !(activeTicketId && !wide) ? (
          <DepartmentPicker
            departments={departments}
            chosen={chosen}
            cases={allCases}
            onPick={(id) => {
              filterQueue({});
              pick(id);
              if (activeTicketId) goTo("queue"); // The open complaint may belong to another department.
            }}
          />
        ) : undefined
      }
    >
      <div className={working ? "panes" : ""}>
      {working && (
        <div className={`pane pane-list ${activeTicketId ? "max-xl:hidden" : ""}`}>
          {!loaded && loadFailed ? <LoadFailed title="Complaints" what="Complaints" onRetry={() => void loadCore(false)} /> : list}
        </div>
      )}
      <Suspense fallback={<PageSkeleton />}>
      <ViewTransition key={activeTicketId ?? activeTab} default="none" enter="page-new" exit="page-old">
      <div className={working ? `min-w-0 xl:h-full xl:min-h-0 ${activeTicketId ? "" : "max-xl:hidden"}` : ""}>
      {activeTicketId ? (
        <CaseDetailPage
          grievanceId={activeTicketId}
          token={token}
          officer={officer}
          categories={categories}
          departments={departments}
          key={activeTicketId}
          notify={notify}
          listed={allCases.find((g) => g.grievance_id === activeTicketId)}
          previousId={neighbour.current(activeTicketId, -1)}
          nextId={neighbour.current(activeTicketId, 1)}
          waiting={queue.find((g) => needsOfficerDecision(g) && g.grievance_id !== activeTicketId)}
          onBack={() => goTo("queue")}
          onTicketUpdated={handleTicketUpdated}
          onSelectTicketId={(id) => openCase(id)}
        />
      ) : (
        <>
          {working && loaded && !firstId && (
            <p className="panel grid h-full place-content-center p-10 text-center text-lg text-slate-600">
              {shownIds.length ? "These complaints are private. Open one when nobody else can see your screen." : "Choose a complaint from the list."}
            </p>
          )}
          {!loaded && loadFailed && ["overview", "teams", "outreach"].includes(activeTab) ? (
            <LoadFailed title={TAB_TITLES[activeTab]} what="Complaints" onRetry={() => void loadCore(false)} />
          ) : null}
          {activeTab === "overview" && (officer.role !== "district_head" || chosen) && (loaded || !loadFailed) && (
            <DeskPage
              token={token}
              officer={officer}
              queue={queue}
              loading={!loaded}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => openCase(g.grievance_id)}
              onOpenFilteredQueue={handleOpenFilteredQueue}
              department={chosen}
              onDelays={() => goTo("sla")}
            />
          )}
          {activeTab === "logins" && (
            <LoginsPage token={token} me={officer} departments={departments} notify={notify} />
          )}
          {activeTab === "overview" && officer.role === "district_head" && !chosen && (loaded || !loadFailed) && (
            <CommandOverviewPage
              token={token}
              queue={queue}
              loading={!loaded}
              categories={categories}
              departments={departments}
              onSelectTicket={(g) => openCase(g.grievance_id)}
              onNavigateTab={handleSelectTab}
              onOpenFilteredQueue={handleOpenFilteredQueue}
              runningDemo={runningDemo}
              onRunDemo={() => void handleRunDemo()}
            />
          )}
          {activeTab === "assistant" && (
            <CommandAssistantPage
              token={token}
              queue={allCases}
              categories={categories}
              departments={departments}
              onOpenTicketId={(id) => openCase(id)}
              onNavigateTab={handleSelectTab}
            />
          )}
          {activeTab === "outreach" && (loaded || !loadFailed) && (
            <OutreachHubPage
              token={token}
              queue={allCases}
              categories={categories}
              departments={departments}
              onOpenTicketId={(id) => openCase(id)}
            />
          )}
          {activeTab === "teams" && (loaded || !loadFailed) && (
            <OfficersTeamsPage
              token={token}
              queue={allCases}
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
              only={only?.ids}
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
              officer={officer}
              onOpenCaseId={openCase}
              onRefreshParent={() => handleRefreshFromChild(true)}
              only={only}
              onSelectTicket={(g) => openCase(g.grievance_id)}
            />
          )}
          {activeTab === "map" && <HotspotMapPage token={token} officer={officer} categories={categories} notify={notify} />}
          {activeTab === "rules" && <RulesPage token={token} categories={categories} onActivated={() => void loadCore(false)} />}
          {activeTab === "history" && (
            <HistoryDatasetPage
              token={token}
              categories={categories}
              departments={departments}
            />
          )}
          {activeTab === "drill" && <DrillPage token={token} notify={notify} onOpenCaseId={openCase} />}
          {activeTab === "extensions" && <ExtensionsPage token={token} />}
          {activeTab === "audit" && <AuditLogsPage token={token} />}
          {activeTab === "proof" && <ProofPage token={token} categories={categories} />}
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
      </ViewTransition>
      </Suspense>
      </div>
      <ShortcutHelp open={showShortcuts} onClose={() => setShowShortcuts(false)} />
      <Toast toast={toast} onClose={() => setToast(null)} />
    </Layout>
  );
}

/** Who is signed in decides what opens: the sign-in, the field worker's page, or the office. */
function Entrance() {
  const { token, officer, head, signOut, passwordChosen } = useAuth();
  const [switching, setSwitching] = useState(false);
  const [later, setLater] = useState(false);
  const [changing, setChanging] = useState(false);
  if (!token || !officer) return <SignInPage />;
  if (officer.must_change_password && !later) return <FirstPasswordPage onLater={() => setLater(true)} />;
  const changePassword = () => setChanging(true);
  const changeOfficer = !GUIDED && (head || officer.may.includes("accounts")) ? () => setSwitching(true) : undefined;
  return (
    <OpenedOffice onChange={() => setSwitching(true)}>
      {officer.role === "field_worker" ? (
        <MyWorkPage token={token} officer={officer} onSignOut={signOut} onChangePassword={head ? undefined : changePassword} />
      ) : (
        <DashboardShell key={head ? token : officer.officer_id} officer={officer} onChangePassword={changePassword} onChangeOfficer={changeOfficer} />
      )}
      <PasswordDialog
        open={changing}
        token={token}
        username={officer.username}
        onClose={() => setChanging(false)}
        onDone={() => {
          passwordChosen();
          setChanging(false);
        }}
      />
      {changeOfficer && <OfficeDialog open={switching} onClose={() => setSwitching(false)} />}
    </OpenedOffice>
  );
}

export default function App() {
  return (
    <AuthProvider>
      {GUIDED ? <Guided><Entrance /></Guided> : <Entrance />}
    </AuthProvider>
  );
}
