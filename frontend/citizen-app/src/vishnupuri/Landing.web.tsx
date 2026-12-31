import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CategoryItem } from "../api/client";
import { Stone, Way } from "../components/Milestone";
import { KindIcon } from "../components/Plate";
import { PROBLEMS, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { LANDING, limitOf } from "../landing/copy";
import { wantList } from "../destination";
import { MARK } from "../landing/logo";
import { createSound } from "./sound";
import { PIN_IDS, useVillage, type Phase, type Wish } from "./useVillage.web";
import { YEARS } from "./view";
import { COMPLAINTS, PLACES, SOURCES, WORDS, type State } from "./words";
import "./village.css";

type Props = {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  categories: CategoryItem[];
  children: React.ReactNode;
};

const OFFICERS = __DEV__ ? `http://${location.hostname}:5173/` : "/officer/"; // The dashboard is part of the same website: frontend/vercel.json.
const LANGUAGES: Array<[AppLanguage, string]> = [["mr", "मराठी"], ["hi", "हिन्दी"], ["en", "English"]];
const STATES: State[] = ["waiting", "fixing", "late", "fixed"];
const LAST = YEARS.length - 1;
const LEARN_MS = 5200;
const STEP_MS = 10500;

/** The front page in a browser: a greeting, how to move, and then Vishnupuri in 3D around SGGSIE&T. The form waits behind one button. */
export function Landing({ language, onChangeLanguage, categories, children }: Props) {
  const w = WORDS[language], old = LANDING[language], t = TRANSLATIONS[language];
  const page = useRef<HTMLDivElement>(null), form = useRef<HTMLDialogElement>(null), about = useRef<HTMLDialogElement>(null);
  const slot = useRef<HTMLDivElement>(null);
  const [phase, setPhase] = useState<Phase>("greet");
  const [tracking, setTracking] = useState(false); // The same form, and afterwards the list instead of the chat.
  const [ready, setReady] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [open, setOpen] = useState<string>();
  const [only, setOnly] = useState<State>();
  const [menu, setMenu] = useState(false);
  const [step, setStep] = useState(-1);
  const [year, setYear] = useState(LAST);
  const [night, setNight] = useState(false);
  const [pins, setPins] = useState(true);
  const [loud, setLoud] = useState(false);
  const [counts, setCounts] = useState<number[]>([]);
  const sound = useRef<ReturnType<typeof createSound>>(undefined);
  const wish = useRef<Wish>({ phase, night, year, step, still: false, ready: () => setReady(true), count: setCounts });
  const village = useVillage(page, wish);
  useEffect(() => void Object.assign(wish.current, { phase, night, year, step }), [phase, night, year, step]);

  // The picture in the greeting is the real 3D map, cut to the space between the words.
  useLayoutEffect(() => {
    const cut = () => {
      const r = slot.current?.getBoundingClientRect();
      if (r) page.current!.style.setProperty("--cut", `inset(${r.top}px ${innerWidth - r.right}px ${innerHeight - r.bottom}px ${r.left}px round 18px)`);
    };
    cut();
    const sizes = new ResizeObserver(cut);
    if (slot.current) sizes.observe(slot.current);
    sizes.observe(page.current!);
    void document.fonts.ready.then(cut);
    return () => sizes.disconnect();
  }, [language, phase]);

  const enter = () => {
    setLeaving(true);
    setTimeout(() => setPhase("learn"), 900);
  };
  useEffect(() => {
    if (phase !== "learn") return;
    const timer = setTimeout(() => setPhase("world"), LEARN_MS);
    return () => clearTimeout(timer);
  }, [phase]);

  const hear = () => {
    sound.current ??= createSound();
    sound.current.play(!loud);
    setLoud(!loud);
  };
  const dark = step < 0 ? night : step === 0 || step === 3;
  useEffect(() => sound.current?.night(dark), [dark, loud]);
  useEffect(() => () => sound.current?.dispose(), []);

  const show = (id: string) => {
    setOpen(id);
    village.current.flyTo(id);
  };
  const back = () => {
    setOpen(undefined);
    village.current.flyTo("all");
  };
  const follow = (to: number) => {
    setOpen(undefined);
    setMenu(false);
    setOnly(undefined);
    if (to >= 0 && to < 4) return setStep(to);
    setStep(-1);
    village.current.flyTo("all");
  };
  // The story goes on by itself, unless the visitor asked for less motion or is busy with a form.
  useEffect(() => {
    if (step < 0 || step > 2 || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => !wish.current.still && setStep((now) => Math.min(3, now + 1)), STEP_MS);
    return () => clearInterval(timer);
  }, [step]);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || wish.current.still) return;
      if (step >= 0) follow(-1);
      else if (open) back();
      else setMenu(false);
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  });

  const raise = (dialog: React.RefObject<HTMLDialogElement | null>) => {
    wish.current.still = true;
    dialog.current?.showModal();
  };
  const begin = (track: boolean) => {
    setTracking(track);
    wantList(track);
    raise(form);
  };
  const lower = () => (wish.current.still = !!form.current?.open || !!about.current?.open);
  const outside = (event: React.MouseEvent<HTMLDialogElement>) => event.target === event.currentTarget && event.currentTarget.close();

  const complaint = COMPLAINTS.find((c) => c.problem === open);
  const place = PLACES.find((p) => p.id === open);
  const seen = PIN_IDS.filter((id) => !only || COMPLAINTS.some((c) => c.problem === id && c.state === only));
  const beside = (by: number) => show(seen[(seen.indexOf(open!) + by + seen.length) % seen.length]);
  const limit = complaint && limitOf(complaint.problem, categories, language);
  const number = (n: number) => n.toLocaleString("en-IN");

  return (
    <div className="vp" data-phase={phase} data-ready={ready || undefined} data-leaving={leaving || undefined} data-story={step >= 0 || undefined} ref={page} lang={language}>
      <canvas tabIndex={phase === "world" ? 0 : -1} role="img" aria-label={w.world} />
      <svg className="vp-goo" aria-hidden="true"><filter id="vp-goo"><feGaussianBlur in="SourceGraphic" stdDeviation="5" result="b" /><feColorMatrix in="b" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9" result="g" /><feComposite in="SourceGraphic" in2="g" operator="atop" /></filter></svg>

      <header className="vp-corner vp-brand">
        <svg viewBox="0 0 64 76" aria-hidden="true" dangerouslySetInnerHTML={{ __html: MARK }} />
        <strong>{language === "en" ? "Takrarsathi" : "तक्रारसाथी"}</strong>
      </header>
      <div className="vp-corner vp-languages">
        {LANGUAGES.map(([id, name]) => (
          <button key={id} type="button" lang={id} aria-pressed={id === language} onClick={() => onChangeLanguage(id)}>{name}</button>
        ))}
      </div>
      <div className="vp-corner vp-doors">
        <a href={OFFICERS}>{old.officers}</a>
        {phase === "greet" ? null : <button type="button" className="vp-report" onClick={() => begin(false)}>{w.report}</button>}
      </div>

      {phase === "greet" ? (
        <main className="vp-greet">
          <h1>
            <span className="vp-word"><i>{w.fly}</i></span>
            <div className="vp-slot" ref={slot} aria-hidden="true" />
            <span className="vp-word"><i>{w.place}</i></span>
          </h1>
          {/* Help comes first. Neither button waits for the 3D map. */}
          <div className="vp-start">
            <button type="button" className="vp-report" onClick={() => begin(false)}>{w.report}</button>
            <button type="button" className="vp-track" onClick={() => begin(true)}>{w.track}</button>
          </div>
          <button type="button" className="vp-enter" disabled={!ready || leaving} onClick={enter}>
            <span>{ready ? w.enter : w.loading}</span>
            <i aria-hidden="true" />
          </button>
          <p className="vp-lead">{w.lead}</p>
          <p className="vp-lead vp-flat" role="alert">{w.flat}</p>
        </main>
      ) : null}

      {phase === "learn" ? (
        <main className="vp-learn" onClick={() => setPhase("world")}>
          <div className="vp-dials">
            {([["drag", w.drag, w.dragTouch], ["zoom", w.zoom, w.zoomTouch]] as const).map(([name, mouse, touch]) => (
              <figure key={name}>
                <svg className={`vp-dial vp-dial-${name}`} viewBox="-60 -60 120 120" aria-hidden="true">
                  <circle r="34" fill="none" stroke="currentColor" strokeWidth="2" />
                  <rect x="-3.5" y="-3.5" width="7" height="7" fill="currentColor" />
                  <path d="M0-50l5 8h-10zM0 50l5-8h-10z" fill="currentColor" />
                  {name === "drag" ? <path d="M-50 0l8-5v10zM50 0l-8-5v10z" fill="currentColor" /> : null}
                </svg>
                <figcaption><span className="vp-mouse">{mouse}</span><span className="vp-touch">{touch}</span></figcaption>
              </figure>
            ))}
          </div>
          <p className="vp-hint"><span>{w.pins[0]}</span><i aria-hidden="true" /><span>{w.pins[1]}</span></p>
          <button type="button" className="vp-skip" autoFocus onClick={() => setPhase("world")}>{w.skip}</button>
        </main>
      ) : null}

      {/* The pins are always there, so that the loop can place them; CSS shows them only in the open world. */}
      <div className="vp-pins" data-off={!pins || step >= 0 || undefined}>
        {PIN_IDS.map((id) => {
          const c = COMPLAINTS.find((one) => one.problem === id);
          const name = c ? PROBLEMS[c.problem][language][0] : PLACES.find((p) => p.id === id)!.name[language];
          return (
            <div key={id} data-pin={id}>
              <button type="button" className="vp-pin" data-state={c?.state ?? "place"} data-off={!seen.includes(id) || undefined} aria-pressed={open === id} aria-label={c ? `${name}, ${c.place[language]}, ${w.states[c.state]}` : name} onClick={() => show(id)}>
                <i /><span>{name}</span>
              </button>
            </div>
          );
        })}
      </div>
      <div className="vp-carry" aria-hidden="true" data-on={step === 0 || step === 1 || undefined}><div><KindIcon icon="light" size={26} />{PROBLEMS.light[language][0]}</div></div>
      <div className="vp-ring" aria-hidden="true"><i /></div>

      {phase === "world" ? (
        <>
          <nav className="vp-top">
            <div className="vp-pill">
              <button type="button" className="vp-play" aria-pressed={step >= 0} onClick={() => follow(step >= 0 ? -1 : 0)}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="12" fill="#fff" />{step >= 0 ? <path d="M8.5 8.5h7v7h-7z" fill="#111f19" /> : <path d="M9.5 7.5l7 4.5-7 4.5z" fill="#111f19" />}</svg>
                <span>{w.follow}</span>
              </button>
              <button type="button" aria-expanded={menu} onClick={() => { setMenu(!menu); setOnly(undefined); }}>{w.complaints}</button>
              {menu ? STATES.map((state) => (
                <button key={state} type="button" className="vp-state" data-state={state} aria-pressed={only === state} onClick={() => { setOnly(only === state ? undefined : state); setPins(true); setStep(-1); back(); }}><i />{w.states[state]}</button>
              )) : null}
              <button type="button" className="vp-round" aria-pressed={loud} aria-label={loud ? w.soundOff : w.soundOn} title={loud ? w.soundOff : w.soundOn} onClick={hear}>
                <svg viewBox="0 0 32 24" className="vp-wave" data-on={loud || undefined}><path d="M-16 12q4-9 8 0t8 0 8 0 8 0 8 0 8 0 8 0" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
              </button>
              <button type="button" className="vp-round" aria-pressed={!pins} aria-label={pins ? w.hidePins : w.showPins} title={pins ? w.hidePins : w.showPins} onClick={() => setPins(!pins)}>
                <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2" /><circle cx="12" cy="12" r={pins ? 4 : 0} fill="currentColor" /></svg>
              </button>
            </div>
          </nav>

          <div className="vp-bottom" data-off={!!open || step >= 0 || undefined}>
            <p key={year} className="vp-stood" role="status">{year < LAST && counts.length ? w.stood(number(counts[year])) : ""}</p>
            <div className="vp-pill">
              <button type="button" className="vp-round" aria-label={w.earlier} disabled={year === 0} onClick={() => setYear(year - 1)}><svg viewBox="0 0 24 24"><path d="M14 6l-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="2" /></svg></button>
              <output className="vp-year"><span key={year}>{YEARS[year]}</span></output>
              <button type="button" className="vp-round" aria-label={w.later} disabled={year === LAST} onClick={() => setYear(year + 1)}><svg viewBox="0 0 24 24"><path d="M10 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" /></svg></button>
              <button type="button" className="vp-round vp-sun" aria-pressed={night} aria-label={night ? w.day : w.night} title={night ? w.day : w.night} onClick={() => setNight(!night)}>
                <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="5" fill="none" stroke="currentColor" strokeWidth="2" /><path d="M12 7a5 5 0 0 1 0 10z" fill="currentColor" /><path className="vp-rays" d="M12 1v3M12 20v3M1 12h3M20 12h3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1" stroke="currentColor" strokeWidth="2" /></svg>
              </button>
            </div>
          </div>
          <button type="button" className="vp-corner vp-how" onClick={() => raise(about)}>{w.how}</button>

          {open ? (
            <section className="vp-panel" data-two={place ? "" : undefined} aria-live="polite">
              <div key={open}>
                <h2>{(complaint ? PROBLEMS[complaint.problem][language][0] : place!.name[language]).split(" ").map((word, i) => <span key={i} className="vp-word"><i style={{ "--n": i } as React.CSSProperties}>{word}</i>{" "}</span>)}</h2>
                {complaint && limit ? (
                  <>
                    <div className="vp-said">
                      <p className="vp-kind">{w.sample}, {complaint.place[language]}</p>
                      <blockquote>{complaint.said[language]}</blockquote>
                    </div>
                    <div className="vp-facts">
                      <Stone stage={complaint.state === "fixed" ? "closed" : complaint.state === "waiting" ? "received" : "working"} due={new Date(Date.now() + complaint.days * 864e5).toISOString()} t={t} />
                      <div>
                        <strong className="vp-state" data-state={complaint.state}><i />{w.states[complaint.state]}</strong>
                        <p>{complaint.state === "fixed" ? w.closedBy : `${old.goesTo}: ${limit.department}`}</p>
                        <Way stage={complaint.state === "fixed" ? "closed" : complaint.state === "waiting" ? "received" : "working"} t={t} />
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="vp-said"><p className="vp-kind">{w.real}</p><p>{place!.text[language]}</p></div>
                )}
              </div>
              <div className="vp-turn">
                <button type="button" onClick={() => beside(-1)}>{w.previous}</button>
                <button type="button" onClick={() => beside(1)}>{w.next}</button>
                <button type="button" onClick={back}>{old.close}</button>
              </div>
            </section>
          ) : null}

          {step >= 0 ? (
            <section className="vp-panel" data-two="" aria-live="polite">
              <div key={step}>
                <h2>{old.signs[step][0].split(" ").map((word, i) => <span key={i} className="vp-word"><i style={{ "--n": i } as React.CSSProperties}>{word}</i>{" "}</span>)}</h2>
                <div className="vp-said"><p>{old.signs[step][1]}</p>{step === 3 ? <p className="vp-kind">{w.closedBy}</p> : null}</div>
              </div>
              <div className="vp-turn">
                <ol aria-hidden="true">{old.signs.map((_, i) => <li key={i} data-on={i <= step || undefined} />)}</ol>
                {step ? <button type="button" onClick={() => follow(step - 1)}>{w.previous}</button> : null}
                <button type="button" onClick={() => follow(step + 1)}>{step === 3 ? w.done : w.next}</button>
              </div>
            </section>
          ) : null}
        </>
      ) : null}

      <dialog ref={about} className="vp-about" aria-label={w.how} onClose={lower}>
        <button type="button" className="vp-close" onClick={() => about.current?.close()} aria-label={old.close}><Cross /></button>
        <h2>{old.title}</h2>
        <p className="vp-big">{old.lead}</p>
        <ol className="vp-signs">{old.signs.map(([title, text]) => <li key={title}><h3>{title}</h3><p>{text}</p></li>)}</ol>
        <div className="vp-signs">{old.worries.map(([title, text]) => <div key={title}><h3>{title}</h3><p>{text}</p></div>)}</div>
        <footer>
          <h3>{w.sources}</h3>
          <p>{w.drawn}</p>
          <ul>{SOURCES.map(([name, link]) => <li key={link}><a href={link}>{name}</a></li>)}</ul>
          <p>{old.note}</p>
          <a className="vp-officers" href={OFFICERS}>{old.officers}</a>
        </footer>
      </dialog>

      <dialog ref={form} className="vp-form" aria-label={tracking ? w.track : w.report} onClose={lower} onClick={outside}>
        <div><h2>{tracking ? w.track : w.report}</h2><button type="button" onClick={() => form.current?.close()} aria-label={old.close}><Cross /></button></div>
        {tracking ? <p className="vp-note">{w.trackNote}</p> : null}
        {children}
      </dialog>
    </div>
  );
}

const Cross = () => <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>;
