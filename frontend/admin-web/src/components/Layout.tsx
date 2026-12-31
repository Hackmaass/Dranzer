import { ArrowLeftRight, Blocks, Building2, ChevronDown, LayoutList, Map as MapIcon, MessageCircleQuestion, Search, Sun } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import type { LiveStreamStatus, Officer } from "../lib/api";
import { GUIDED } from "../lib/guided";
import { useDistrict } from "../lib/district";
import { pagesOf, titleOf, type AdminTab } from "../lib/pages";
import { useMenu } from "../lib/wide";
import { Segments } from "./Segments";

interface Area {
  label: string;
  icon: typeof Sun;
  pages: AdminTab[];
}

/** The places to be. The pages of a place stand below them in the menu, or above the page where the menu is narrow. */
const AREAS: Area[] = [
  { label: "Today", icon: Sun, pages: ["overview"] },
  { label: "Complaints", icon: LayoutList, pages: ["queue", "sla", "duplicates"] },
  { label: "District", icon: MapIcon, pages: ["map", "teams", "outreach"] },
  { label: "Office", icon: Building2, pages: ["logins", "rules", "history", "audit", "proof", "drill", "guide"] },
  { label: "Extensions", icon: Blocks, pages: ["extensions"] },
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
  onSearch: () => void;
  onExportCsv: () => void;
  onShowShortcuts: () => void;
  onChangePassword: () => void;
  /** Only for the head of the district. */
  onChangeOfficer?: () => void;
  onSignOut: () => void;
  /** Stands above every page: which department is shown. */
  picker?: ReactNode;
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
  onSearch,
  onExportCsv,
  onShowShortcuts,
  onChangePassword,
  onChangeOfficer,
  onSignOut,
  picker,
  children,
}: LayoutProps) {
  const district = useDistrict();
  const menu = useMenu();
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

  const accountAction = (action: () => void) => () => {
    accountRef.current?.removeAttribute("open");
    action();
  };

  const areaButton = (area: Area, className: string) => (
    <button key={area.label} type="button" className={className} aria-current={area === here ? "page" : undefined} onClick={() => onSelectTab(area.pages[0])}>
      <area.icon className="size-5 shrink-0" aria-hidden="true" />
      <span>{area.label}</span>
      {area.pages.includes("queue") && stats.needsDecision > 0 && <b>{stats.needsDecision}</b>}
    </button>
  );

  const pageButtons = here.pages.map((page) => {
    const counted = COUNTED[page];
    return (
      <button key={page} type="button" className={menu ? "side-page" : "choice"} aria-current={page === activeTab ? "page" : undefined} onClick={() => onSelectTab(page)}>
        <span>{page === "queue" ? "All complaints" : titleOf(page, officer)}</span>
        {counted && stats[counted] > 0 && <span className="tabular-nums">{stats[counted]}</span>}
      </button>
    );
  });

  return (
    <div className="shell">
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

      {/* A bar on a phone, the black menu at the side on everything larger. */}
      <header className="bar">
        <button type="button" className="side-brand" onClick={() => onSelectTab("overview")}>
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-slate-900">
            <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" width={26} height={31} />
          </span>
          <span className="min-w-0 leading-5 lg:max-2xl:sr-only">
            <span className="block text-lg font-bold leading-6">Takrarsathi</span>
            <span className="block truncate text-xs leading-4 opacity-80">{district && `${district.name.en} district`}</span>
          </span>
        </button>

        <button type="button" className="side-search" aria-label="Search complaints" onClick={onSearch}>
          <Search className="size-5 shrink-0" aria-hidden="true" />
          <span className="max-2xl:hidden">Search complaints</span>
          <kbd className="max-2xl:hidden">/</kbd>
        </button>

        <nav id="officer-nav" aria-label="Places" className="side-places">
          {areas.map((area) => areaButton(area, "side-place"))}
        </nav>

        {menu && here.pages.length > 1 && (
          <div className="side-pages">
            <p id="area-name">{here.label}</p>
            <nav id="area-nav" aria-labelledby="area-name">{pageButtons}</nav>
          </div>
        )}

        <div className="side-end">
          {/* The lists follow by themselves. Only a lost line needs a button. */}
          <span role="status" data-live={liveStatus === "live" || undefined} className="live">
            <i aria-hidden="true" />
            <span className={liveStatus === "live" ? "max-2xl:sr-only" : "lg:max-2xl:sr-only"}>{liveStatus === "live" ? "Up to date" : liveStatus === "connecting" ? "Connecting" : "No connection"}</span>
            {liveStatus === "reconnecting" && (
              <button type="button" className="min-h-8 font-semibold underline underline-offset-4" onClick={onRefresh} disabled={refreshing}>
                Try now
              </button>
            )}
          </span>
          {allowed.includes("assistant") && (
            <button type="button" className="grid size-11 place-items-center rounded-full aria-[current]:bg-amber-400 lg:hidden" aria-label="Assistant" aria-current={activeTab === "assistant" ? "page" : undefined} onClick={() => onSelectTab("assistant")}>
              <MessageCircleQuestion className="size-5" aria-hidden="true" />
            </button>
          )}
          {onChangeOfficer && (
            <button type="button" className="side-office" onClick={onChangeOfficer}>
              <ArrowLeftRight className="size-5 shrink-0" aria-hidden="true" />
              <span>Change officer</span>
            </button>
          )}
          <details ref={accountRef} className="relative">
            <summary className="account">
              <span className="account-face" aria-hidden="true">{officer.full_name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase()}</span>
              <span className="min-w-0 flex-1 truncate text-left max-md:sr-only lg:max-2xl:sr-only">{officer.full_name}</span>
              <ChevronDown className="size-4 shrink-0 lg:max-2xl:hidden" aria-hidden="true" />
            </summary>
            <div className="absolute right-0 z-10 mt-2 w-72 lg:bottom-full lg:left-0 lg:right-auto lg:mb-2 lg:mt-0 rounded-xl bg-white p-2 text-slate-900 shadow-(--shadow-float) [&_:focus-visible]:!outline-brand-600">
              <p className="border-b border-slate-200 px-3 pb-3 pt-1 text-sm">
                <span className="block font-semibold">{officer.role_title}</span>
                <span className="block text-slate-600">
                  {officer.department_name || (officer.taluka ? `${officer.taluka} taluka` : "The whole district")}
                </span>
              </p>
              {[
                ...(onChangeOfficer ? [{ label: "Change officer", action: onChangeOfficer }] : []),
                { label: refreshing ? "Loading" : "Load everything again", action: onRefresh, disabled: refreshing },
                { label: "Download all cases (CSV)", action: onExportCsv },
                { label: "Keyboard shortcuts", action: onShowShortcuts, mouse: true },
                ...(officer.may.includes("supervise") && !GUIDED
                  ? [{ label: runningDemo ? "Creating demo cases" : "Create demo cases", action: onRunDemo, disabled: runningDemo }]
                  : []),
                ...(GUIDED || officer.role !== "district_head" && onChangeOfficer ? [] : [{ label: "Change my password", action: onChangePassword }]),
                { label: GUIDED ? "All offices" : "Log out", action: onSignOut },
              ].map(({ label, action, disabled, mouse }: { label: string; action: () => void; disabled?: boolean; mouse?: boolean }) => (
                <button
                  key={label}
                  type="button"
                  disabled={disabled}
                  onClick={accountAction(action)}
                  className={`block min-h-10 w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-100 disabled:opacity-55 pointer-coarse:min-h-11 ${mouse ? "max-lg:hidden" : ""}`}
                >
                  {label}
                </button>
              ))}
            </div>
          </details>
        </div>
      </header>

      {picker}

      {!menu && here.pages.length > 1 && (
        <div className={`tabs ${caseOpen ? "max-xl:hidden" : ""}`}>
          <Segments as="nav" id="area-nav" aria-label={here.label}>{pageButtons}</Segments>
        </div>
      )}

      <main id="main" tabIndex={-1} className={`min-w-0 outline-none ${caseOpen ? "" : "max-lg:pb-24"} ${bleed ? "" : "sheet pb-16 pt-3"}`}>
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
