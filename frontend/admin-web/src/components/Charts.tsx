import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import type { Grievance } from "../lib/api";
import { formatTimeLeft, needsOfficerDecision } from "../lib/plainEnglish";
import { Stone } from "./ui";

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** A number that counts to its value from where it was. A screen reader hears only the value. */
export function Count({ value, unit = "" }: { value: number; unit?: string }) {
  const [shown, setShown] = useState(() => (still() ? value : 0));
  const now = useRef(shown);
  useEffect(() => {
    const from = now.current;
    if (from === value) return;
    const began = performance.now();
    let frame = 0;
    const move = (time: number) => {
      const way = still() ? 1 : Math.min(1, Math.max(0, (time - began) / 700));
      now.current = Math.round(from + (value - from) * (1 - (1 - way) ** 3));
      setShown(now.current);
      if (way < 1) frame = requestAnimationFrame(move);
    };
    frame = requestAnimationFrame(move);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return (
    <>
      <span aria-hidden="true">{shown}{unit}</span>
      <span className="sr-only">{value}{unit}</span>
    </>
  );
}

/** The four caps of a milestone, and one without a colour. */
export type Tone = "waiting" | "working" | "late" | "soon" | "done" | "plain";

export interface Share { key: string; tone: Tone; label: string; value: number; foot: string; onOpen: () => void }

/** All complaints as one bar. Each part is as long as its share, has its number and its words, and opens what is behind it. */
export function Strip({ label, parts }: { label: string; parts: Share[] }) {
  return (
    <nav className="strip" aria-label={label}>
      {parts.filter((part) => part.value > 0).map(({ key, tone, label: name, value, foot, onOpen }) => (
        <button key={key} type="button" data-tone={tone} style={{ flexGrow: value }} onClick={onOpen}>
          <b className="tall"><Count value={value} /></b>
          <span className="min-w-0">
            <span className="block font-bold">{name}</span>
            <span className="block text-sm">{foot}</span>
          </span>
        </button>
      ))}
    </nav>
  );
}

const ARC = "M30 125 A90 90 0 0 1 210 125";
const TICKS = Array.from({ length: 31 }, (_, i) => {
  const a = Math.PI * (1 - i / 30);
  const end = i % 5 === 0 ? 114 : 109;
  return { x1: 120 + 104 * Math.cos(a), y1: 125 - 104 * Math.sin(a), x2: 120 + end * Math.cos(a), y2: 125 - end * Math.sin(a) };
});

/** How many of a hundred. Only for a share that has a full mark. */
export function Gauge({ percent, label, note }: { percent: number; label: string; note: string }) {
  const a = Math.PI * (1 - percent / 100);
  return (
    <div className="gauge">
      <svg viewBox="0 0 240 140" role="img" aria-label={`${label}: ${percent}%`}>
        {TICKS.map((tick, i) => (
          <line key={i} {...tick} data-lit={i <= percent * 0.3 || undefined} />
        ))}
        <path d={ARC} />
        <path d={ARC} className="grow-ring" pathLength={100} strokeDasharray={`${percent} 100`} />
        <circle cx={120 + 90 * Math.cos(a)} cy={125 - 90 * Math.sin(a)} r="11" />
      </svg>
      <p aria-hidden="true">
        <b><Count value={percent} unit="%" /></b>
        <small>{note}</small>
      </p>
    </div>
  );
}

export type Slice = [name: string, n: number, paint: string];

/** Parts of a whole. The names with their numbers stand beside it; the one that is pointed at is read in the middle. */
export function Donut({ total, parts }: { total: number; parts: Slice[] }) {
  const [on, setOn] = useState<number | null>(null);
  const shown = parts.filter(([, n]) => n > 0);
  // The last part gets what is left, so that the parts are always 100 together.
  const percents = shown.map(([, n]) => Math.round((n / total) * 100));
  percents[percents.length - 1] = 100 - percents.slice(0, -1).reduce((sum, n) => sum + n, 0);
  const largest = shown.reduce((best, [, n], i) => (n > shown[best][1] ? i : best), 0);
  const read = on !== null && on < shown.length ? on : largest;
  let start = 0;
  return (
    <div className="donut">
      <div className="relative size-44 shrink-0" aria-hidden="true">
        <svg viewBox="0 0 160 160" className="size-full -rotate-90">
          {shown.map(([name, n, paint], i) => {
            const long = (n / total) * 100;
            const from = start;
            start += long;
            return (
              <circle
                key={name}
                cx="80" cy="80" r="64" fill="none" strokeWidth={on === i ? 25 : 21} pathLength={100} stroke={paint}
                strokeDasharray={`${Math.max(0.4, long - (shown.length > 1 ? 0.8 : 0))} 100`}
                strokeDashoffset={-from}
                opacity={on === null || on === i ? 1 : 0.35}
                onPointerEnter={() => setOn(i)}
                onPointerLeave={() => setOn(null)}
              />
            );
          })}
        </svg>
        <p className="pointer-events-none absolute inset-0 grid place-content-center px-8 text-center">
          <b className="text-3xl font-bold tabular-nums tracking-tight">{percents[read]}%</b>
          <small className="text-xs leading-4 text-slate-600">{shown[read][0]}</small>
        </p>
      </div>
      <dl className="text-sm">
        {shown.map(([name, n, paint], i) => (
          <div key={name} className="donut-row" data-on={on === i || undefined} onPointerEnter={() => setOn(i)} onPointerLeave={() => setOn(null)}>
            <dt><i style={{ background: paint }} aria-hidden="true" />{name}</dt>
            <dd><b>{n}</b> <span>{percents[i]}%</span></dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

const DAY = 86_400_000;
const ROOM = 6;

/** Every open complaint on the day when its promise ends. One day is chosen, and its complaints stand below, ready to open. */
export function Deadlines({ cases, nameOf, onOpen, onMore }: { cases: Grievance[]; nameOf: (g: Grievance) => string; onOpen: (g: Grievance) => void; onMore: () => void }) {
  const id = useId();
  const buttons = useRef<Array<HTMLButtonElement | null>>([]);
  const midnight = new Date().setHours(0, 0, 0, 0);
  const days = Array.from({ length: 9 }, () => [] as Grievance[]); // late, today and the next six days, later
  for (const g of cases) {
    const due = new Date(g.due_at).getTime();
    days[due < Date.now() ? 0 : Math.min(8, 1 + Math.max(0, Math.floor((due - midnight) / DAY)))].push(g);
  }
  const [picked, setPicked] = useState<number | null>(null);
  const [pointed, setPointed] = useState<number | null>(null);
  const chosen = picked ?? Math.max(0, days.findIndex((day) => day.length > 0));
  const lens = pointed ?? chosen;
  const label = (i: number, long = false) =>
    i === 0 ? "Late" : i === 1 ? "Today" : i === 8 ? "Later" : new Date(midnight + (i - 1) * DAY + DAY / 2).toLocaleDateString("en-IN", long ? { weekday: "long", day: "numeric", month: "short" } : { weekday: "short" });
  const toneOf = (i: number) => (i === 0 ? "late" : i === 1 ? "waiting" : "working");
  const step = Math.max(1, Math.ceil(Math.max(...days.map((day) => day.length)) / 4));
  const top = step * 4;
  const high = (n: number) => `${(n / top) * 100}%`;
  const onKey = (i: number) => (event: KeyboardEvent) => {
    const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: 8 }[event.key];
    if (to === undefined || to < 0 || to > 8) return;
    event.preventDefault();
    setPicked(to);
    buttons.current[to]?.focus();
  };
  const list = days[chosen];

  return (
    <section className="panel board-part flex flex-col" aria-labelledby={`${id}-title`}>
      <header className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id={`${id}-title`} className="section-title">Deadlines, day by day</h2>
        <p className="text-sm text-slate-600">{cases.length} open</p>
      </header>
      <div className="days" role="group" aria-label="Choose a day. The arrow keys go from day to day." onPointerLeave={() => setPointed(null)} style={{ "--at": lens } as CSSProperties}>
        <div className="days-lines" aria-hidden="true">
          {[4, 3, 2, 1, 0].map((n) => <span key={n}>{n * step}</span>)}
        </div>
        <div className="days-bars">
          <span className="days-lens" data-tone={toneOf(lens)} aria-hidden="true"><i style={{ height: high(days[lens].length) }} /></span>
          {days.map((day, i) => (
            <button
              key={i}
              ref={(el) => { buttons.current[i] = el; }}
              type="button"
              tabIndex={i === chosen ? 0 : -1}
              aria-pressed={i === chosen}
              aria-label={`${label(i, true)}: ${day.length} ${day.length === 1 ? "complaint" : "complaints"}`}
              onPointerEnter={(event) => event.pointerType === "mouse" && setPointed(i)}
              onClick={() => setPicked(i)}
              onKeyDown={onKey(i)}
            >
              <span className="days-bar" data-tone={toneOf(i)}><i style={{ height: high(day.length) }} /></span>
              <span className="days-name">{label(i)}</span>
            </button>
          ))}
          {/* What the bar says, in words, while it is pointed at. */}
          {pointed !== null && <span className="days-tip" style={{ bottom: `min(${high(days[lens].length)}, 100% - 4.5rem)`, "--lean": lens / 8 } as CSSProperties} aria-hidden="true">
            <b>{label(lens, true)}</b>
            <span>{days[lens].length} due, {days[lens].filter(needsOfficerDecision).length} waiting for you</span>
          </span>}
        </div>
      </div>
      <div className="mt-5 border-t border-slate-200 pt-4" aria-live="polite">
        <h3 className="text-sm font-semibold text-slate-600">{label(chosen, true)}</h3>
        {list.length === 0 ? (
          <p className="mt-1 text-sm text-slate-600">No promise ends then.</p>
        ) : (
          <ul className="mt-2 grid gap-1.5 sm:grid-cols-2 2xl:grid-cols-3">
            {list.slice(0, ROOM).map((g) => (
              <li key={g.grievance_id} className="min-w-0">
                <button type="button" className="due" onClick={() => onOpen(g)}>
                  <Stone ticket={g} />
                  <span className="min-w-0">
                    <span className="block truncate font-semibold">{nameOf(g)}</span>
                    <span className="block truncate text-slate-600">{g.broad_location_locality}, {g.broad_location_taluka}</span>
                    <span className="sr-only">{formatTimeLeft(g).text}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {list.length > ROOM && (
          <button type="button" className="btn btn-quiet mt-1" onClick={onMore}>{list.length - ROOM} more in the list</button>
        )}
      </div>
    </section>
  );
}
