import { Check } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import { useAuth } from "../lib/auth";
import { leaveGuided } from "../lib/guided";
import { qr } from "../lib/qr";
import { OFFICES, officeOf, pathFor, stepsOf, useStory, type Office, type Step } from "../lib/story";

const useHash = () =>
  useSyncExternalStore(
    (changed) => {
      window.addEventListener("hashchange", changed);
      return () => window.removeEventListener("hashchange", changed);
    },
    () => window.location.hash
  );
const toOffices = () => {
  window.location.hash = "/demo";
};

/** Every office opens without a password. Between them there is one thin bar, and below it the dashboard as it always is. */
export function Guided({ children }: { children: ReactNode }) {
  const { token, officer, openRole, loading } = useAuth();
  const { found, away, again } = useStory();
  const steps = useMemo(() => stepsOf(found), [found]);
  const hash = useHash();
  const [opening, setOpening] = useState<Office | null>(null);

  const open = useCallback(
    async (office: Office) => {
      setOpening(office);
      const ready = openRole(office.choice); // The old office is gone at once, so it never shows the page of the next one.
      window.location.hash = `/${pathFor(office, found)}`;
      if (!(await ready)) toOffices();
      setOpening(null);
    },
    [openRole, found]
  );

  // Logged out, or the session is over.
  const lost = !token && !loading && !opening && hash !== "#/demo";
  useEffect(() => {
    if (lost) toOffices();
  }, [lost]);

  if (hash === "#/demo" && !opening) {
    return <OfficesPage steps={steps} id={found?.grievance.grievance_id} away={away} onOpen={open} onAgain={again} />;
  }

  const here = opening ?? (officer && officeOf(officer, found));
  const turn = steps.find((step) => step.state === "now");
  const at = OFFICES.findIndex((office) => office.choice.role === here?.choice.role && office.choice.department_id === here.choice.department_id);
  const following = OFFICES[(at + 1) % OFFICES.length];
  // The office that has to do something. When it is the citizen's turn, the list says so.
  const next = found && turn ? turn.office : following;
  const waiting = !!found && !!turn && next?.name !== here?.name;
  return (
    <div className="switched">
      <nav className="switch" aria-label="Offices">
        <p className="min-w-0 truncate">
          <span className="max-sm:sr-only">Switch office: </span>
          <strong className="font-semibold">{here?.name}</strong>
        </p>
        <button
          type="button"
          className="btn"
          data-turn={waiting || undefined}
          disabled={!!opening}
          onClick={() => (next === null || !turn ? toOffices() : void open(next.name === here?.name ? following : next))}
        >
          Next office
        </button>
        <button type="button" className="btn btn-quiet" onClick={toOffices}>
          All offices
        </button>
      </nav>
      {token && !opening ? children : <div className="min-h-dvh" role="status" aria-label="Opening the office" />}
    </div>
  );
}

function PhoneCode({ address }: { address: string }) {
  const rows = useMemo(() => qr(address), [address]);
  const size = rows.length + 8;
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="w-full rounded-2xl bg-white" role="img" aria-label="Code for the phone" shapeRendering="crispEdges">
      <path fill="#111f19" d={rows.flatMap((row, y) => row.map((dark, x) => (dark ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("")} />
    </svg>
  );
}

const MARK: Record<Step["state"], string> = {
  done: "bg-emerald-600 text-white",
  now: "bg-amber-400 text-slate-900",
  later: "border border-slate-400 text-slate-600",
  skipped: "border border-slate-300 text-slate-400",
};

function OfficesPage({ steps, id, away, onOpen, onAgain }: { steps: Step[]; id?: string; away: boolean; onOpen: (office: Office) => void; onAgain: () => void }) {
  const phone = `${import.meta.env.VITE_PHONE_URL || window.location.origin}/?demo=1`;
  const turn = steps.find((step) => step.state === "now");
  return (
    <main className="grid min-h-dvh gap-3 p-3 lg:grid-cols-[minmax(20rem,2fr)_3fr] lg:gap-4 lg:p-4">
      <section className="deep px-6 pb-8 pt-6 lg:px-10 lg:py-10">
        <div className="lg:sticky lg:top-10">
          <div className="flex items-center gap-3 text-2xl font-bold">
            <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" width={32} height={38} />
            Takrarsathi
          </div>
          <h1 className="tall mt-6 text-[2.5rem] leading-[1.05] lg:text-[clamp(3rem,4vw,4.75rem)]">One complaint, every office</h1>
          <div className="mt-6 grid gap-6 sm:grid-cols-[14rem_minmax(0,1fr)] lg:grid-cols-1 xl:grid-cols-[14rem_minmax(0,1fr)]">
            <div className="max-w-56">
              <PhoneCode address={phone} />
            </div>
            <ol className="list-decimal space-y-3 pl-5 marker:text-amber-400">
              <li>
                Scan the code with a phone, or{" "}
                <a className="font-semibold text-amber-400 underline underline-offset-4" href={`${window.location.origin}/?demo=1`} target="_blank" rel="noreferrer">
                  open it on this computer
                </a>
                .
              </li>
              <li>Press “Continue” two times.</li>
              <li>
                Write: <strong className="font-semibold">Pipe burst, road damaged, street light off</strong>
              </li>
              <li>Answer the questions and press “Yes, register it”.</li>
            </ol>
          </div>
        </div>
      </section>

      <section className="panel px-4 py-6 sm:px-8 lg:py-10" aria-labelledby="story-title">
        <div className="mx-auto max-w-2xl">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div aria-live="polite">
              <h2 id="story-title" className="page-title">{id ?? "Waiting for the complaint"}</h2>
              <p className="mt-1 text-slate-600">
                {away ? "No connection. Trying again." : !id ? "It appears here by itself." : !turn ? "The complaint is closed." : turn.office ? `Now: ${turn.office.name}` : "Now: the citizen, on the phone"}
              </p>
            </div>
            {id && turn?.office && (
              <button type="button" className="btn btn-primary min-h-12" onClick={() => onOpen(turn.office!)}>
                Open {turn.office.name}
              </button>
            )}
          </div>

          <ol className="mt-6">
            {steps.map(({ office, what, state }, index) => {
              const row = (
                <>
                  <span className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-bold tabular-nums ${MARK[state]}`}>
                    {state === "done" ? <Check className="size-4" aria-label="Done" /> : index + 1}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold">{office?.name ?? "Citizen"}</span>
                    <span className="block text-sm text-slate-600">{what}</span>
                  </span>
                </>
              );
              const look = `flex w-full items-center gap-4 rounded-2xl px-3 py-2.5 text-left ${state === "now" ? "bg-amber-50" : ""} ${state === "skipped" ? "opacity-60" : ""}`;
              return (
                <li key={index} aria-current={state === "now" ? "step" : undefined}>
                  {office ? (
                    <button type="button" className={`${look} hover:bg-slate-100`} onClick={() => onOpen(office)}>
                      {row}
                      <span className="text-sm font-semibold underline underline-offset-4">Open</span>
                    </button>
                  ) : (
                    <div className={look}>{row}</div>
                  )}
                </li>
              );
            })}
          </ol>

          <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 border-t border-slate-200 pt-4">
            {id && (
              <button type="button" className="btn btn-quiet" onClick={onAgain}>
                Start again with a new complaint
              </button>
            )}
            <button type="button" className="btn btn-quiet" onClick={leaveGuided}>
              Officer sign in
            </button>
          </div>
        </div>
      </section>
    </main>
  );
}
