import { Building2, ChevronDown, LayoutList, Map as MapIcon, MessageCircleQuestion, Sun } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { LiveStreamStatus, Officer } from "../lib/api";
import { useDistrict } from "../lib/district";
import { pagesOf, titleOf, type AdminTab } from "../lib/pages";

interface Area {
  label: string;
  icon: typeof Sun;
  pages: AdminTab[];
}

/** Five places to be. The pages of a place are the tabs below the bar. */
const AREAS: Area[] = [
  { label: "Today", icon: Sun, pages: ["overview"] },
  { label: "Complaints", icon: LayoutList, pages: ["queue", "sla", "duplicates"] },
  { label: "District", icon: MapIcon, pages: ["map", "teams", "outreach"] },
  { label: "Office", icon: Building2, pages: ["logins", "rules", "history", "audit", "proof", "drill", "guide"] },
  { label: "Assistant", icon: MessageCircleQuestion, pages: ["assistant"] },
];
const COUNTED: Partial<Record<AdminTab, keyof LayoutProps["stats"]>> = { sla: "slaAtRisk", duplicates: "clusters" };

interface LayoutProps {
  activeTab: AdminTab;
  /** The page brings its own edges: the first page, and the complaints with their panes. */
  bleed: boolean;
  /** On a phone the decision about the open case takes the place of the tabs. */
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
  bleed,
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
  const accountRef = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const closeAccount = (event: MouseEvent) => {
      if (!accountRef.current?.contains(event.target as Node)) accountRef.current?.removeAttribute("open");
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") accountRef.current?.removeAttribute("open");
    };
    document.addEventListener("click", closeAccount);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", closeAccount);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const allowed = pagesOf(officer);
  const areas = AREAS.map((area) => ({ ...area, pages: area.pages.filter((page) => allowed.includes(page)) }))
    .filter((area) => area.pages.length > 0)
    // A place with one page has the name of that page.
    .map((area) => (area.pages.length === 1 && !["Today", "Assistant"].includes(area.label) ? { ...area, label: titleOf(area.pages[0], officer) } : area));
  const here = areas.find((area) => area.pages.includes(activeTab)) ?? areas[0];

  // The open tab is in sight, also when the row is longer than the phone.
  const tabsRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const tab = tabsRef.current?.querySelector<HTMLElement>("[aria-current]");
    if (tab) tabsRef.current!.scrollLeft = tab.offsetLeft - 48;
  }, [activeTab]);

  const accountAction = (action: () => void) => () => {
    accountRef.current?.removeAttribute("open");
    action();
  };

  const areaButton = (area: Area, className: string) => (
    <button key={area.label} type="button" className={className} aria-current={area === here ? "page" : undefined} onClick={() => onSelectTab(area.pages[0])}>
      <area.icon className="size-5 lg:hidden" aria-hidden="true" />
      <span>{area.label}</span>
      {area.pages.includes("queue") && stats.needsDecision > 0 && <b>{stats.needsDecision}</b>}
    </button>
  );

  return (
    <div className="min-h-dvh" data-tabs={here.pages.length > 1 || undefined} data-case={caseOpen || undefined}>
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

      <header className="bar on-plate">
        <button type="button" className="flex min-w-0 items-center gap-2.5 text-left" onClick={() => onSelectTab("overview")}>
          <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" width={27} height={32} />
          <span className="min-w-0 leading-5">
            <span className="block text-lg font-bold leading-5">Takrarsathi</span>
            <span className="block truncate text-xs leading-4 text-[#d5e8dd]">{district && `${district.name.en} district`}</span>
          </span>
        </button>

        <nav id="officer-nav" aria-label="Places" className="flex h-full gap-1 max-lg:hidden">
          {areas.map((area) => areaButton(area, "area"))}
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-1">
          {/* The lists follow by themselves. Only a lost line needs a button. */}
          <span role="status" className={`flex items-center gap-2 text-xs text-[#d5e8dd] ${liveStatus === "live" ? "max-xl:sr-only" : ""}`}>
            <span className={`size-2 rounded-full ${liveStatus === "live" ? "bg-emerald-300" : "bg-amber-400"}`} aria-hidden="true" />
            {liveStatus === "live" ? "Up to date" : liveStatus === "connecting" ? "Connecting" : "No connection"}
            {liveStatus === "reconnecting" && (
              <button type="button" className="min-h-8 font-semibold text-white underline underline-offset-4" onClick={onRefresh} disabled={refreshing}>
                Try now
              </button>
            )}
          </span>
          {allowed.includes("assistant") && (
            <button type="button" className="grid size-11 place-items-center lg:hidden" aria-label="Assistant" aria-current={activeTab === "assistant" ? "page" : undefined} onClick={() => onSelectTab("assistant")}>
              <MessageCircleQuestion className="size-5" aria-hidden="true" />
            </button>
          )}
          <details ref={accountRef} className="relative">
            <summary className="flex min-h-11 list-none items-center gap-2 rounded-sm px-2 text-sm font-semibold hover:bg-white/10 lg:px-3 [&::-webkit-details-marker]:hidden">
              <span className="max-w-24 truncate sm:max-w-56">{officer.full_name}</span>
              <ChevronDown className="size-4 shrink-0" aria-hidden="true" />
            </summary>
            <div className="absolute right-0 z-10 mt-2 w-64 rounded-lg bg-white p-2 text-slate-900 shadow-(--shadow-float) [&_:focus-visible]:!outline-brand-600">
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
                  ? [{ label: runningDemo ? "Creating demo cases" : "Create demo cases", action: onRunDemo, disabled: runningDemo }]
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
      </header>

      {here.pages.length > 1 && (
        <nav ref={tabsRef} id="area-nav" aria-label={here.label} className={`tabs ${caseOpen ? "max-xl:hidden" : ""}`}>
          {here.pages.map((page) => {
            const counted = COUNTED[page];
            return (
              <button key={page} type="button" className="choice" aria-current={page === activeTab ? "page" : undefined} onClick={() => onSelectTab(page)}>
                {page === "queue" ? "All complaints" : titleOf(page, officer)}
                {counted && stats[counted] > 0 && <span>{stats[counted]}</span>}
              </button>
            );
          })}
        </nav>
      )}

      <main id="main" tabIndex={-1} className={`min-w-0 outline-none ${caseOpen ? "" : "max-lg:pb-20"} ${bleed ? "" : "sheet pb-16 pt-7"}`}>
        {children}
      </main>

      {!caseOpen && (
        <nav className="dock on-plate lg:hidden" aria-label="Places">
          {areas.filter((area) => area.label !== "Assistant").map((area) => areaButton(area, "tab"))}
        </nav>
      )}
    </div>
  );
}
