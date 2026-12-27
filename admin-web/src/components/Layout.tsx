import { useDistrict } from "../lib/district";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  Compass,
  CopyCheck,
  Database,
  KeyRound,
  LayoutList,
  MapPin,
  Menu,
  PhoneCall,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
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
    heading: "Tools",
    items: [
      { id: "teams", icon: Users },
      { id: "map", icon: MapPin },
      { id: "assistant", icon: Bot },
      { id: "outreach", icon: PhoneCall },
      { id: "logins", icon: KeyRound },
    ],
  },
  {
    heading: "Records",
    items: [
      { id: "history", icon: Database },
      { id: "audit", icon: ShieldCheck },
      { id: "guide", icon: BookOpen },
    ],
  },
];

interface LayoutProps {
  activeTab: AdminTab;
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

  useEffect(() => {
    const closeAccount = (event: MouseEvent) => {
      if (!accountRef.current?.contains(event.target as Node)) accountRef.current?.removeAttribute("open");
    };
    document.addEventListener("click", closeAccount);
    return () => document.removeEventListener("click", closeAccount);
  }, []);

  const pages = pagesOf(officer);
  const groups = MENU.map((group) => ({ ...group, items: group.items.filter((item) => pages.includes(item.id)) }));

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

      <aside className="on-green bg-brand-900 text-white lg:sticky lg:top-0 lg:h-dvh lg:overflow-y-auto">
        <div className="flex items-center justify-between px-4 py-4 lg:px-6 lg:py-6">
          <div className="flex items-center gap-3">
            <img src="/logo.png" alt="" width={36} height={36} className="rounded-lg" />
            <div>
              <div className="font-display text-lg font-semibold leading-6">Nivaran</div>
              <div className="text-xs text-brand-200">{district && `${district.name.en} district`}</div>
            </div>
          </div>
          <button
            type="button"
            className="grid size-11 place-items-center rounded-lg lg:hidden"
            aria-label="Menu"
            aria-expanded={menuOpen}
            aria-controls="officer-nav"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <Menu className="size-6" aria-hidden="true" />
          </button>
        </div>

        <nav
          id="officer-nav"
          aria-label="Officer navigation"
          className={`space-y-6 px-3 pb-6 lg:block ${menuOpen ? "" : "hidden"}`}
        >
          {groups.map((group) => (
            <div key={group.heading}>
              <h2 className="px-3 pb-2 text-xs font-medium text-brand-300">{group.heading}</h2>
              {group.items.map(({ id, icon: Icon, count: counted }) => {
                const count = counted && stats[counted];
                return (
                <button
                  key={id}
                  type="button"
                  className="nav-item"
                  aria-current={activeTab === id ? "page" : undefined}
                  onClick={() => {
                    setMenuOpen(false);
                    onSelectTab(id);
                  }}
                >
                  <Icon className="size-4 shrink-0" aria-hidden="true" />
                  <span className="flex-1">{titleOf(id, officer)}</span>
                  {!!count && <span className="text-xs tabular-nums">{count}</span>}
                </button>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      <div className="min-w-0">
        <header className="flex min-h-14 flex-wrap items-center justify-end gap-x-4 gap-y-2 border-b border-slate-200 bg-white px-4 py-2 lg:px-8">
          <span className="mr-auto flex items-center gap-2 text-xs text-slate-600">
            <span
              className={`size-2 rounded-full ${liveStatus === "live" ? "bg-brand-500" : "bg-amber-500"}`}
              aria-hidden="true"
            />
            {liveStatus === "live" ? "Live" : liveStatus === "connecting" ? "Connecting" : "Reconnecting"}
          </span>
          <button type="button" className="btn btn-quiet" onClick={onRefresh} disabled={refreshing}>
            {refreshing ? "Refreshing" : "Refresh"}
          </button>
          <details ref={accountRef} className="relative">
            <summary className="btn list-none [&::-webkit-details-marker]:hidden">{officer.full_name}</summary>
            <div className="absolute right-0 z-[1050] mt-2 w-64 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
              <p className="border-b border-slate-200 px-3 pb-3 pt-1 text-sm">
                <span className="block font-semibold">{officer.role_title}</span>
                <span className="block text-slate-600">
                  {officer.department_name || (officer.taluka ? `${officer.taluka} taluka` : "The whole district")}
                </span>
              </p>
              {[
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
                  className="block min-h-10 w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-100 disabled:opacity-55"
                >
                  {label}
                </button>
              ))}
            </div>
          </details>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[80rem] px-4 py-6 outline-none lg:px-8 lg:py-8">
          {children}
        </main>
      </div>
    </div>
  );
}
