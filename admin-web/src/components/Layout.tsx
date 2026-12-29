import { useDistrict } from "../lib/district";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  Compass,
  CopyCheck,
  Database,
  Ellipsis,
  FlaskConical,
  Stamp,
  KeyRound,
  LayoutList,
  MapPin,
  Menu,
  PhoneCall,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { LiveStreamStatus, Officer } from "../lib/api";
import { pagesOf, titleOf, type AdminTab } from "../lib/pages";

const MENU: Array<{ heading: string; items: Array<{ id: AdminTab; icon: typeof LayoutList; count?: keyof LayoutProps["stats"] }> }> = [
  {
    heading: "Work",
    items: [
      { id: "overview", icon: Compass },
      { id: "queue", icon: LayoutList, count: "needsDecision" },
      { id: "duplicates", icon: CopyCheck, count: "clusters" },
      { id: "sla", icon: AlertTriangle, count: "slaAtRisk" },
    ],
  },
  {
    heading: "District",
    items: [
      { id: "teams", icon: Users },
      { id: "map", icon: MapPin },
      { id: "drill", icon: FlaskConical },
    ],
  },
  {
    heading: "More",
    items: [
      { id: "assistant", icon: Bot },
      { id: "outreach", icon: PhoneCall },
      { id: "logins", icon: KeyRound },
      { id: "history", icon: Database },
      { id: "audit", icon: ShieldCheck },
      { id: "proof", icon: Stamp },
      { id: "guide", icon: BookOpen },
    ],
  },
];

/** On a phone these pages stand under the thumb; all others are under "More". */
const TABS: Array<{ id: AdminTab; label: string }> = [
  { id: "overview", label: "Home" },
  { id: "queue", label: "Complaints" },
  { id: "sla", label: "Delays" },
];

interface LayoutProps {
  activeTab: AdminTab;
  /** A case is open: it takes the whole width, and on a phone its decision takes the place of the tabs. */
  caseOpen: boolean;
  onSelectTab: (tab: AdminTab) => void;
  officer: Officer;
  stats: { needsDecision: number; slaAtRisk: number; clusters: number };
  refreshing: boolean;
  runningDemo: boolean;
  liveStatus?: LiveStreamStatus;
  onRefresh: () => void;
  onRunDemo: () => void;
  onExportCsv: () => void;
  onShowShortcuts: () => void;
  onChangePassword: () => void;
  onSignOut: () => void;
  children: ReactNode;
}

export function Layout({
  activeTab,
  caseOpen,
  onSelectTab,
  officer,
  stats,
  refreshing,
  runningDemo,
  liveStatus = "connecting",
  onRefresh,
  onRunDemo,
  onExportCsv,
  onShowShortcuts,
  onChangePassword,
  onSignOut,
  children,
}: LayoutProps) {
  const district = useDistrict();
  const [menuOpen, setMenuOpen] = useState(false);
  const accountRef = useRef<HTMLDetailsElement>(null);
  const navRef = useRef<HTMLElement>(null);
  // The pages that are not needed every day are folded away.
  const [moreOpen, setMoreOpen] = useState(false);
  const inMore = MENU[2].items.some((item) => item.id === activeTab);

  // The white plate slides to the page that is open now.
  useLayoutEffect(() => {
    const item = navRef.current?.querySelector<HTMLElement>("[aria-current]");
    navRef.current?.style.setProperty("--now", `${item?.offsetTop ?? -100}px`);
  }, [activeTab, menuOpen, moreOpen, officer]);

  useEffect(() => {
    const closeAccount = (event: MouseEvent) => {
      if (!accountRef.current?.contains(event.target as Node)) accountRef.current?.removeAttribute("open");
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      accountRef.current?.removeAttribute("open");
      setMenuOpen(false);
    };
    document.addEventListener("click", closeAccount);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", closeAccount);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const pages = pagesOf(officer);
  const groups = MENU.map((group) => ({ ...group, items: group.items.filter((item) => pages.includes(item.id)) }));
  const tabs = TABS.filter((tab) => pages.includes(tab.id));

  const open = (id: AdminTab) => {
    setMenuOpen(false);
    onSelectTab(id);
  };
  const accountAction = (action: () => void) => () => {
    accountRef.current?.removeAttribute("open");
    action();
  };

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main")?.focus();
        }}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[1200] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="on-plate sticky top-0 z-[1050] flex h-14 items-center justify-between gap-3 bg-brand-900 px-3 text-white lg:h-dvh lg:flex-col lg:items-stretch lg:justify-start lg:px-0">
        <div className="flex min-w-0 items-center gap-3 lg:px-5 lg:pb-3 lg:pt-5">
          <img src="/logo.svg" alt="" width={32} height={38} />
          <div className="min-w-0">
            <div className="text-lg font-semibold leading-6">Nivaran</div>
            <div className="truncate text-xs leading-4 text-brand-200">{district && `${district.name.en} district`}</div>
          </div>
        </div>

        <nav
          ref={navRef}
          id="officer-nav"
          aria-label="Officer navigation"
          className={`space-y-5 overflow-y-auto bg-brand-900 px-3 pb-6 pt-2 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-[calc(3.75rem+env(safe-area-inset-bottom))] max-lg:top-14 lg:relative lg:block lg:min-h-0 lg:flex-1 ${menuOpen ? "" : "max-lg:hidden"}`}
        >
          <span className="nav-now" aria-hidden="true" />
          {groups.map((group) => (
            <div key={group.heading} role="group" aria-label={group.heading}>
              {group.heading === "More" ? (
                <button type="button" className="nav-item" aria-expanded={moreOpen || inMore} disabled={inMore} onClick={() => setMoreOpen((now) => !now)}>
                  <Ellipsis className="size-[1.125rem] shrink-0" aria-hidden="true" />
                  More pages
                </button>
              ) : (
                <p aria-hidden="true" className="px-3 pb-1 text-xs font-medium text-brand-300">{group.heading}</p>
              )}
              {(group.heading !== "More" || moreOpen || inMore) && group.items.map(({ id, icon: Icon, count: counted }) => {
                const count = counted && stats[counted];
                return (
                  <button
                    key={id}
                    type="button"
                    className="nav-item"
                    aria-current={activeTab === id ? "page" : undefined}
                    onClick={() => open(id)}
                  >
                    <Icon className="size-[1.125rem] shrink-0" aria-hidden="true" />
                    <span className="flex-1">{titleOf(id, officer)}</span>
                    {!!count && (
                      <span
                        className={`min-w-6 rounded px-1.5 text-center text-xs font-semibold tabular-nums ${id === "queue" ? "bg-amber-400 text-slate-900" : "bg-white/15 [[aria-current]>&]:bg-brand-100"}`}
                      >
                        {count}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="flex shrink-0 items-center gap-3 lg:flex-col lg:items-stretch lg:gap-2 lg:border-t lg:border-white/15 lg:p-3">
          {/* The lists follow by themselves. Only a lost line needs a button. */}
          <span role="status" className={`flex items-center gap-2 text-xs text-brand-200 lg:px-3 ${liveStatus === "live" ? "max-lg:sr-only" : ""}`}>
            <span className={`size-2 rounded-full ${liveStatus === "live" ? "bg-emerald-300" : "bg-amber-400"}`} aria-hidden="true" />
            {liveStatus === "live" ? "Live" : liveStatus === "connecting" ? "Connecting" : "No connection"}
            {liveStatus === "reconnecting" && (
              <button type="button" className="min-h-8 font-semibold text-white underline underline-offset-4" onClick={onRefresh} disabled={refreshing}>
                Try now
              </button>
            )}
          </span>
          <details ref={accountRef} className="relative">
            <summary className="flex min-h-11 list-none items-center rounded-lg bg-white/10 px-3 text-sm font-semibold hover:bg-white/20 [&::-webkit-details-marker]:hidden">
              <span className="max-w-32 truncate lg:max-w-none">{officer.full_name}</span>
            </summary>
            <div className="absolute right-0 mt-2 w-64 rounded-lg border border-slate-900 bg-white p-2 text-slate-900 shadow-lg lg:bottom-full lg:left-0 lg:right-auto lg:mb-2 lg:mt-0">
              <p className="border-b border-slate-200 px-3 pb-3 pt-1 text-sm">
                <span className="block font-semibold">{officer.role_title}</span>
                <span className="block text-slate-600">
                  {officer.department_name || (officer.taluka ? `${officer.taluka} taluka` : "The whole district")}
                </span>
              </p>
              {[
                { label: "Load everything again", action: onRefresh },
                { label: "Download all cases (CSV)", action: onExportCsv },
                { label: "Keyboard shortcuts", action: onShowShortcuts },
                ...(officer.may.includes("supervise")
                  ? [
                      {
                        label: runningDemo ? "Creating demo cases" : "Create demo cases",
                        action: onRunDemo,
                        disabled: runningDemo,
                      },
                    ]
                  : []),
                { label: "Change my password", action: onChangePassword },
                { label: "Log out", action: onSignOut },
              ].map(({ label, action, disabled }: { label: string; action: () => void; disabled?: boolean }) => (
                <button
                  key={label}
                  type="button"
                  disabled={disabled}
                  onClick={accountAction(action)}
                  className="block min-h-10 w-full rounded-lg pointer-coarse:min-h-11 px-3 py-2 text-left text-sm hover:bg-slate-100 disabled:opacity-55"
                >
                  {label}
                </button>
              ))}
            </div>
          </details>
        </div>
      </aside>

      <main
        id="main"
        tabIndex={-1}
        className={caseOpen ? "min-w-0 outline-none" : "mx-auto w-full min-w-0 max-w-[80rem] px-4 pb-28 pt-6 outline-none lg:px-8 lg:py-8"}
      >
        {children}
      </main>

      {(!caseOpen || menuOpen) && (
        <div className="on-plate fixed inset-x-0 bottom-0 z-[1050] flex bg-brand-900 pb-[env(safe-area-inset-bottom)] lg:hidden" role="group" aria-label="Pages">
          {tabs.map(({ id, label }) => {
            const { icon: Icon, count: counted } = MENU[0].items.find((item) => item.id === id)!;
            const count = counted ? stats[counted] : 0;
            return (
              <button key={id} type="button" className="tab" aria-current={!menuOpen && activeTab === id ? "page" : undefined} onClick={() => open(id)}>
                <span className="relative">
                  <Icon className="size-5" aria-hidden="true" />
                  {count > 0 && (
                    <span className={`absolute -right-4 -top-1.5 min-w-4.5 rounded px-1 text-center text-[0.75rem] font-bold leading-4.5 ${id === "queue" ? "bg-amber-400 text-slate-900" : "bg-white/25 text-white"}`}>
                      {count}
                    </span>
                  )}
                </span>
                {label}
              </button>
            );
          })}
          <button type="button" className="tab" aria-expanded={menuOpen} aria-controls="officer-nav" onClick={() => setMenuOpen((now) => !now)}>
            <Menu className="size-5" aria-hidden="true" />
            More
          </button>
        </div>
      )}
    </div>
  );
}
